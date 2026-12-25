"""Read saved results first. Bounded arithmetic, no eval, scripts or network."""
from decimal import Decimal, ROUND_HALF_UP
from openpyxl.formula import Tokenizer
from openpyxl.utils import range_boundaries
import operator, math, re

OPS={'+':operator.add,'-':operator.sub,'*':operator.mul,'/':operator.truediv,
     '=':operator.eq,'<>':operator.ne,'>':operator.gt,'<':operator.lt,
     '>=':operator.ge,'<=':operator.le}
PREC={k:1 for k in OPS}
PREC.update({'+':2,'-':2,'*':3,'/':3})

def number(x):
    if x is None:return 0
    if not isinstance(x,(int,float)) or not math.isfinite(x):raise ValueError
    return x

class WorkbookValues:
    def __init__(self,wb,cache):
        self.wb,self.cache=wb,cache
        self.busy=set()
        self.memo={}
        self.budget=2000000
    def read(self,s,c):
        if c.data_type=='e':raise ValueError
        if c.data_type!='f':return c.value
        k=s.title,c.coordinate
        val=self.cache[k[0]][k[1]]
        if val.data_type=='e':raise ValueError
        if val.value is not None:return val.value
        if k in self.memo:return self.memo[k]
        if k in self.busy or len(self.busy)>48:raise ValueError
        self.busy.add(k)
        try:
            v=self.parse(s,c.value)
            if isinstance(v,list):raise ValueError
            self.memo[k]=v
            return v
        finally:self.busy.remove(k)
    def value(self,s,c):
        try:return self.read(s,c)
        except (ValueError,KeyError,TypeError,IndexError,ArithmeticError,RecursionError,AttributeError,SyntaxError):
            return self.cache[s.title][c.coordinate].value if c.data_type=='f' and self.cache[s.title][c.coordinate].value is not None else str(c.value)
    def refs(self,s,ref):
        if '!' in ref:
            name,ref=ref.rsplit('!',1)
            s=self.wb[name.strip("'").replace("''","'")]
        if not re.fullmatch(r'\$?[A-Za-z]{1,3}\$?\d{1,7}(:\$?[A-Za-z]{1,3}\$?\d{1,7})?',ref):raise ValueError
        a,b,c,d=range_boundaries(ref)
        n=(c-a+1)*(d-b+1)
        self.budget-=n
        if self.budget<0 or n>100000 or a>c or b>d:raise ValueError
        return [self.read(s,s._cells[(r,k)]) if (r,k) in s._cells else None
                for r in range(b,d+1) for k in range(a,c+1)]
    def parse(self,s,formula):
        from openpyxl.formula.tokenizer import TokenizerError
        if not isinstance(formula,str) or len(formula)>4096:raise ValueError
        try:ts=[t for t in Tokenizer(formula).items if t.type!='WHITE-SPACE'][::-1]
        except TokenizerError:raise ValueError
        def expr(level=0):
            t=ts.pop()
            if t.type=='FUNC' and t.subtype=='OPEN':
                args=[]
                while ts[-1].value!=')':
                    args.append(expr())
                    if ts[-1].value==',':ts.pop()
                    elif ts[-1].value!=')':raise ValueError
                ts.pop()
                v=call(t.value[:-1].upper(),args)
            elif t.value=='(':
                v=expr()
                if ts.pop().value!=')':raise ValueError
            elif t.type=='OPERATOR-PREFIX' and t.value in ('-','+'):
                v=number(expr(4))*(-1 if t.value=='-' else 1)
            elif t.subtype=='RANGE':
                vals=self.refs(s,t.value)
                v=vals if ':' in t.value else vals[0]
            elif t.subtype=='NUMBER':v=number(float(t.value))
            elif t.subtype=='TEXT':v=t.value[1:-1].replace('""','"')
            elif t.subtype=='LOGICAL':v=t.value.upper()=='TRUE'
            else:raise ValueError
            while ts:
                op=ts[-1].value
                if op=='%':ts.pop();v=number(v)/100;continue
                if PREC.get(op,-1)<level:break
                ts.pop()
                right=expr(PREC[op]+1)
                if isinstance(v,str) and isinstance(right,str) and op in ('=','<>'):
                    v=OPS[op](v.casefold(),right.casefold())
                else:v=number(OPS[op](number(v),number(right)))
            return v
        result=expr()
        if ts:raise ValueError
        return result

def call(name,args):
    if name=='IF' and len(args)==3 and isinstance(args[0],(bool,int,float)):return args[1] if args[0] else args[2]
    if name=='ROUND' and len(args)==2 and abs(number(args[1]))<25:
        return float(Decimal(str(number(args[0]))).quantize(Decimal(1).scaleb(-int(args[1])),rounding=ROUND_HALF_UP))
    if name=='ABS' and len(args)==1:return abs(number(args[0]))
    nums=[number(x) for arg in args for x in (arg if isinstance(arg,list) else [arg]) if type(x) in (float,int)]
    if name=='SUM':return math.fsum(nums)
    if name=='AVERAGE':return math.fsum(nums)/len(nums)
    if name=='COUNT':return len(nums)
    if name=='MAX':return max(nums,default=0)
    if name=='MIN':return min(nums,default=0)
    raise ValueError

def display(v,fmt):
    if v is None:return ''
    if isinstance(v,bool):return 'TRUE' if v else 'FALSE'
    if not isinstance(v,(int,float)):return str(v)
    section=fmt.split(';')[0]
    if section in ('General','@'):return format(v,'.15g')
    mask=re.search(r'[0#,]+(?:\.[0#]+)?',section)
    if not mask:return str(v)
    digs=min(15,len(mask[0].partition('.')[2]))
    prefix=next((x for x in ('¥','$','€','￥','£') if x in section),'')
    pct='%' if '%' in section else ''
    return prefix+format(v*(100 if pct else 1),(',' if ',' in mask[0] else '')+f'.{digs}f')+pct
