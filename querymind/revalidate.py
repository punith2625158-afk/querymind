"""Preserve only plan hints, not cached costs, answers or credits, across scoped writes."""
from .adaptive import AdaptiveSession

class HintSession(AdaptiveSession):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.hints={}
    def invalidate(self):
        super().invalidate(); self.hints.clear()
    def shift_segment(self,segment,offset):
        if segment not in range(5) or not isinstance(offset,int): raise ValueError('invalid segment or offset')
        if self.conn.in_transaction: raise RuntimeError('unexpected transaction')
        if self._token()!=self.token: self.invalidate()
        hints={q:e.order for q,e in self.cache.items() if e.order and q.segment!=segment}
        self.write('UPDATE sales SET channel_id=(channel_id+?)%40 WHERE customer_id IN (SELECT id FROM customers WHERE segment=?)',(offset%40,segment))
        self.hints=hints
    def _alternatives(self,q):
        candidates=super()._alternatives(q); hint=self.hints.get(q)
        return ((hint,)+tuple(o for o in candidates if o!=hint)) if hint in candidates else candidates
    def execute(self,q):
        old=self.min_visits
        try:
            if self._token()!=self.token: self.invalidate()
            if q in self.hints: self.min_visits=min(old,(100+self.credit_percent-1)//self.credit_percent+1)
            result=super().execute(q); result['hint_available']=q in self.hints; return result
        finally: self.min_visits=old
