import re, math

class textStat:
    def Calc(self,t,sw=[],ign=True):
        if t == None or len(t)==0: return {'w':0,'u':0,'m':0}
        ws=re.findall(r'[A-Za-zА-Яа-яІіЇїЄє]+',t)
        res=[]
        for x in ws:
            if ign==True: x=x.lower()
            if len(x)>=3 and x not in sw:
                res.append(x)
        cnt=len(res)
        uniq=len(set(res))
        mins=math.ceil(cnt/200) if cnt>0 else 0
        return {'w':cnt,'u':uniq,'m':mins}
