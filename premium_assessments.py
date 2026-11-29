"""Validate and grade weighted objective answers. All answer keys stay server-side."""
from decimal import Decimal, DecimalException
import unicodedata
from premium_resources import integer

def normalized_answer(value):
    return ' '.join(unicodedata.normalize('NFKC',value).casefold().split())

def bounded_decimal(value):
    if len(str(value))>64:
        raise ValueError('Número demasiado extenso.')
    try:
        result=Decimal(str(value).replace(',','.'))
        if not result.is_finite() or abs(result)>Decimal('1e12'):
            raise ValueError()
        return result
    except (DecimalException,ValueError):
        raise ValueError('Resposta numérica inválida.') from None

def validate_questions(questions):
    if not isinstance(questions,list) or len(questions)>10:
        raise ValueError('Utilize até dez perguntas por aula.')
    result=[]
    for q in questions:
        if not isinstance(q,dict) or not isinstance(q.get('prompt'),str) or not 1<=len(q['prompt'])<=1000:
            raise ValueError('Enunciado inválido.')
        kind=q.get('type','single')
        weight=q.get('weight',1)
        if type(weight) is not int or not 1<=weight<=10:
            raise ValueError('A ponderação deve estar entre um e dez.')
        if kind in ('single','multiple','boolean'):
            options=q.get('options')
            if not isinstance(options,list) or not 2<=len(options)<=6 or any(not isinstance(o,str) or not 1<=len(o)<=500 for o in options):
                raise ValueError('Opções inválidas.')
            if kind=='boolean' and len(options)!=2: raise ValueError('Use duas opções para verdadeiro/falso.')
            answer=q.get('answer')
            if kind=='multiple':
                if not isinstance(answer,list) or not answer or any(type(v) is not int or not 0<=v<len(options) for v in answer) or len(set(answer))!=len(answer):
                    raise ValueError('Indique as alternativas correctas.')
                answer=sorted(answer)
            elif type(answer) is not int or not 0<=answer<len(options):
                raise ValueError('Indique uma alternativa correcta.')
            clean={'prompt':q['prompt'],'options':options,'answer':answer}
        elif kind=='short':
            answer=q.get('answer')
            if not isinstance(answer,list) or not 1<=len(answer)<=10 or any(not isinstance(a,str) or not 1<=len(normalized_answer(a))<=200 for a in answer):
                raise ValueError('Indique até dez respostas textuais aceites.')
            clean={'prompt':q['prompt'],'answer':[normalized_answer(a) for a in answer],'options':[]}
        elif kind=='numeric':
            answer=bounded_decimal(q.get('answer'))
            tolerance=bounded_decimal(q.get('tolerance','0'))
            if tolerance<0:raise ValueError('A tolerância não pode ser negativa.')
            clean={'prompt':q['prompt'],'answer':str(answer),'tolerance':str(tolerance),'options':[]}
        else: raise ValueError('Tipo de avaliação inválido.')
        # Keep legacy representation unchanged for existing exercises.
        if kind!='single' or weight!=1:
            clean.update(type=kind,weight=weight)
        result.append(clean)
    return result

def from_form(form):
    questions=[]
    for index in range(10):
        prompt=form.get('question_'+str(index),'').strip()
        if not prompt:continue
        kind=form.get('question_type_'+str(index),'single')
        options=[line.strip() for line in form.get('options_'+str(index),'').splitlines() if line.strip()]
        raw=form.get('answer_'+str(index),'').strip()
        weight=integer(form.get('weight_'+str(index),'1'),1,10)
        if kind=='multiple': answer=[integer(v.strip(),1,len(options))-1 for v in raw.split(',')]
        elif kind=='short': answer=[v.strip() for v in raw.split('|') if v.strip()]
        elif kind=='numeric': answer=raw
        else: answer=integer(raw,1,len(options))-1
        questions.append(dict(prompt=prompt,type=kind,options=options,answer=answer,weight=weight,tolerance=form.get('tolerance_'+str(index),'0') or '0'))
    return validate_questions(questions)

def grade(questions, form):
    score=total=0
    for n,q in enumerate(questions):
        name='answer_'+str(n)
        kind=q.get('type','single'); weight=q.get('weight',1); total+=weight
        raw=form.get(name,'')
        correct=False
        if kind=='multiple':
            values=form.getlist(name)
            correct=len(values)==len(set(values)) and sorted(values)==sorted(str(v) for v in q['answer'])
        elif kind=='short':
            correct=len(raw)<=500 and normalized_answer(raw) in q['answer']
        elif kind=='numeric':
            try:correct=abs(bounded_decimal(raw)-bounded_decimal(q['answer']))<=bounded_decimal(q['tolerance'])
            except ValueError:correct=False
        else:correct=raw==str(q['answer'])
        if correct:score+=weight
    return score,total

def editorial_answer(q):
    if not q:return '1'
    kind=q.get('type','single')
    if kind=='multiple':return ','.join(str(i+1) for i in q['answer'])
    if kind=='short':return ' | '.join(q['answer'])
    if kind=='numeric':return q['answer']
    return str(q['answer']+1)
