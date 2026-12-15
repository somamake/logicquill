"""Clock-domain analysis on the structural IR (no draw.io dependency).

The domain of an instance clock pin is the driver of its net:
  top input port  -> that port name (primary domain)
  instance output -> '<instance>.<pin>' (derived clock, e.g. ripple counter stage)
  unconnected     -> no domain
Components are not looked into, so a clock through combinational logic is its own derived domain.
"""
from core.ir import lib_for,resolve

PALETTE=['#0072B2','#D55E00','#009E73','#CC79A7','#E69F00','#56B4E9']  # Okabe-Ito (yellow omitted)
RESET_COLOR='#666666'

def analyze(d,lib=None,port_colors=None):
 """port_colors: optional {port name: color} chosen by the user for primary domains."""
 lib=lib or lib_for(d);r,_=resolve(d,lib);port_colors=port_colors or {}
 driver={b:n['driver'] for n in r['nets'] for b in n['sinks']}
 implicit={b for n in r['nets'] for b in n.get('implicit',[])}
 pins={};resets={}
 for i in r['instances']:
  m=lib.get(i['module'])
  for p in (m['ports'] if m else []):
   ep=i['name']+'.'+p['name']
   if p['direction']!='input':continue
   src=driver.get(ep);dom=None if src is None else src[4:] if src.startswith('top.') else src
   if p.get('role')=='clock':pins[ep]={'domain':dom,'derived':bool(src) and not src.startswith('top.'),'implicit':ep in implicit}
   elif p.get('role')=='reset':resets[ep]={'domain':dom,'implicit':ep in implicit}
 order=[p['name'] for p in r['ports'] if p['direction']=='input' and p.get('role')=='clock']
 order+=sorted({v['domain'] for v in pins.values() if v['domain'] and v['domain'] not in order})
 colors={name:port_colors.get(name) or PALETTE[k%len(PALETTE)] for k,name in enumerate(order)}
 # Nets that clock at least one pin, keyed by their driver endpoint.
 drivers={n['driver']:pins[b]['domain'] for n in r['nets'] for b in n['sinks'] if b in pins and pins[b]['domain']}
 return {'pins':pins,'resets':resets,'colors':colors,'drivers':drivers}
