
#  Autor by Lander (c) 2026. Created for Standart-N LLT
from collections import defaultdict
w1 =[{'id':'12','profile':1,'quant':10},{'id':'13','profile':1,'quant':20}]
w2 =[{'id':'12','profile':1,'quant':10},{'id':'14','profile':1,'quant':30},{'id':'15','profile':1,'quant':30}]

combined_list = w1 + w2

summary = defaultdict(int)

for item in combined_list:
    key = (item['id'], item['profile'])
    summary[key] += item['quant']

result = [{'id': k[0], 'profile': k[1], 'quant': v} for k, v in summary.items()]

print(result)