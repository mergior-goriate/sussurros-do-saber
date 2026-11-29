"""Optional authenticated Cloudinary raw assets. Never expose origin URLs to readers."""
import hashlib
import io
import os
import re
import time
import uuid
from urllib.parse import urlsplit
import requests
import cloudinary
from cloudinary import uploader, utils
from cloudinary.exceptions import Error as CloudinaryError
from flask import abort, current_app
from itsdangerous import URLSafeTimedSerializer, BadSignature

def configured():
    return os.getenv('PREMIUM_PRIVATE_STORAGE','database') == 'cloudinary'

def setup():
    names=('CLOUDINARY_CLOUD_NAME','CLOUDINARY_API_KEY','CLOUDINARY_API_SECRET')
    if not all(os.getenv(k) for k in names):
        raise ValueError('Configure o armazenamento privado antes de carregar materiais.')
    cloudinary.config(cloud_name=os.environ[names[0]],api_key=os.environ[names[1]],api_secret=os.environ[names[2]],secure=True)

def store_private(payload):
    setup()
    ident='premium-private/'+uuid.uuid4().hex+'.bin'
    try:
        result=uploader.upload(io.BytesIO(payload),resource_type='raw',type='authenticated',
            public_id=ident,overwrite=False,timeout=120)
        if result.get('public_id')!=ident or result.get('type')!='authenticated' or result.get('resource_type')!='raw' or result.get('bytes')!=len(payload):
            raise ValueError('O fornecedor não confirmou um ficheiro privado.')
        return ident
    except (CloudinaryError,OSError) as exc:
        raise ValueError('Não foi possível guardar o material privado.') from exc

def read_payload(row):
    if not row.external_id:
        return row.payload
    try:
        setup()
        if not re.fullmatch(r'premium-private/[a-f0-9]{32}\.bin',row.external_id):
            raise ValueError()
        url=utils.private_download_url(row.external_id,'',resource_type='raw',type='authenticated',expires_at=int(time.time())+60)
        parsed=urlsplit(url)
        if parsed.scheme!='https' or parsed.netloc!='api.cloudinary.com':
            raise ValueError()
        with requests.get(url,stream=True,timeout=(5,30),allow_redirects=False) as response:
            if response.status_code!=200:raise ValueError()
            data=bytearray()
            for chunk in response.iter_content(65536):
                data.extend(chunk)
                if len(data)>row.size:raise ValueError()
        if len(data)!=row.size or hashlib.sha256(data).hexdigest()!=row.digest:
            raise ValueError()
        return bytes(data)
    except (ValueError,CloudinaryError,requests.RequestException,OSError):
        abort(503,description='Material privado temporariamente indisponível.')

def signer():
    return URLSafeTimedSerializer(current_app.secret_key,salt='premium-file-delivery-v1')

def lease(row,account,download):
    return signer().dumps({'id':row.id,'digest':row.digest,'owner':account.id if account else None,'download':download})

def validate_lease(token,row,account,download):
    try:
        data=signer().loads(token,max_age=120)
        if data!={'id':row.id,'digest':row.digest,'owner':account.id if account else None,'download':download}:
            abort(403)
    except BadSignature:abort(403)
