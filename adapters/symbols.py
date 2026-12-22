"""Presentation-only symbol templates (ANSI / IEEE Std 91 style) and user-authored draw.io geometry.

Built-in symbols (version builtin-3):
- Pins are short stubs (shape=line) whose single connection point is the outer tip; pin names are
  written inside the body. A circle on a pin means inversion (active-low), as in ANSI.
- Inputs on the left, outputs on the right; the clock is the bottom-most left pin, marked with the
  dynamic-input triangle inside the body; resets (and MUX select) are on the bottom edge.
- Gates use draw.io's built-in electrical logic gate shape, NOT is a triangle with a bubble, a buffer the
  same triangle without it, MUX is a trapezoid, a constant is a pentagon flag (like an input port)
  with its value written in it, a bit slice / concatenation a thin bar (like a bus tap) with short stubs.
  Everything renders in plain draw.io.
- Grid 10, pin pitch 20: every connection tip lies on the grid when the body does.
Mirroring (rtl_mirror) swaps left and right (e.g. an inverter in a feedback path pointing left).
"""
import json, re, copy, math, hashlib, xml.etree.ElementTree as E
from core.ir import library, part_dir, active

GRID, PITCH, STUB, BUBBLE = 10, 20, 20, 8
BUILTIN = 'builtin-3'
COMMON = 'strokeColor=#000000;fontSize=10;resizable=0;movable=0;rotatable=0;html=0;'
# draw.io rotates the connection points of a shape with direction=south by 90 degrees: (x, y) is drawn at
# (1-y, x). The bottom stub's tip, the middle of its lower end (0.5, 1), is therefore written as (1, 0.5).
STUB_STYLES = {
 'L': 'shape=line;points=[[0,0.5,0,0,0]];labelPosition=right;verticalLabelPosition=middle;align=left;verticalAlign=middle;spacingLeft=3;',
 'R': 'shape=line;points=[[1,0.5,0,0,0]];labelPosition=left;verticalLabelPosition=middle;align=right;verticalAlign=middle;spacingRight=3;',
 'T': 'shape=line;direction=north;points=[[1,0.5,0,0,0]];labelPosition=center;verticalLabelPosition=bottom;align=center;verticalAlign=top;spacingTop=1;',
 'B': 'shape=line;direction=south;points=[[1,0.5,0,0,0]];labelPosition=center;verticalLabelPosition=top;align=center;verticalAlign=bottom;spacingBottom=1;',
}
DECO = 'connectable=0;movable=0;resizable=0;rotatable=0;editable=0;html=0;'
BODY = 'whiteSpace=wrap;html=0;connectable=0;fillColor=#ffffff;strokeColor=#000000;fontSize=11;fontStyle=1;'
# Expression box (v1.12.0): the text is the source, written in the body as typed (monospace, left aligned);
# editable with a double click, which is how the person changes it.
EXPR = 'rounded=0;whiteSpace=nowrap;html=0;connectable=0;fillColor=#ffffff;strokeColor=#000000;fontSize=11;fontFamily=Courier New;align=left;verticalAlign=middle;'
SHAPES = {'block': 'rounded=0;verticalAlign=top;spacingTop=2;',
          'mux': 'shape=trapezoid;direction=south;perimeter=trapezoidPerimeter;size=0.2;',
          'not': 'shape=triangle;direction=east;perimeter=trianglePerimeter;',
          'const': 'shape=mxgraph.arrows2.arrow;dy=0;dx=10;notch=0;direction=east;'}
# Slice / concat: a thick vertical line in a 10-wide cell; the bit range is written below it (net names and
# bus width marks sit above the wires).
TAP = 'shape=line;direction=south;strokeWidth=3;strokeColor=#000000;fillColor=none;html=0;connectable=0;fontSize=9;labelPosition=center;verticalLabelPosition=bottom;align=center;verticalAlign=top;spacingTop=0;'

def stub_style(side, clock=False):
 s = STUB_STYLES[side] + 'fillColor=none;' + COMMON
 return s.replace('spacingLeft=3', 'spacingLeft=11') if clock else s

def params_of(meta, inst_params):
 return {**meta.get('parameters', {}), **(inst_params or {})}

def shown_parameters(meta, inst_params):
 """Parameters written under the symbol: those that differ from the default, plus the ones that
 define what the part does (component.json display_parameters, e.g. the comparator's VALUE).
 Parameters already written in the body (label_parameters, e.g. a constant's value) are left out."""
 ps = params_of(meta, inst_params); keep = set(meta.get('display_parameters', [])); body = set(meta.get('label_parameters', [])) | set(meta.get('derived', {}))
 return {k: v for k, v in ps.items() if k not in body and (k in keep or v != meta['parameters'].get(k))}

def body_text(meta, inst_params):
 """Text written in the body when it depends on parameters (a constant: 0, 1, 8'hA5); else None."""
 kind = meta.get('symbol'); ps = params_of(meta, inst_params)
 if kind == 'slice':
  lsb, w = ps.get('LSB', 0), ps.get('WIDTH', 1)
  if type(lsb) != int or type(w) != int: return None
  return f'[{lsb}]' if w == 1 else f'[{lsb + w - 1}:{lsb}]'
 if kind == 'concat': return ''
 if kind != 'const': return None
 w, v = ps.get('WIDTH', 1), ps.get('VALUE', 0)
 if type(w) != int or type(v) != int: return None
 return str(v) if w == 1 else f"{w}'h{v:X}"

def params_text(meta, inst_params):
 return ' '.join(f'{k}={v}' for k, v in shown_parameters(meta, inst_params).items())

def pin_label(meta, port, inst_params):
 """Label template from component.json pin_labels (%PARAM% replaced), default: the port name."""
 t = meta.get('pin_labels', {}).get(port['name'], port['name'])
 ps = params_of(meta, inst_params)
 return re.sub(r'%([A-Za-z_][A-Za-z0-9_]*)%', lambda m: str(ps.get(m.group(1), m.group(0))), t), t

def sides(meta):
 """(left, bottom, right) port lists. Clock is the last (bottom-most) left pin."""
 forced = meta.get('pin_sides', {})
 left, bottom, right, clocks = [], [], [], []
 for p in meta['ports']:
  side = forced.get(p['name'])
  if side == 'bottom' or (side is None and p.get('role') == 'reset'): bottom.append(p)
  elif p['direction'] == 'output': right.append(p)
  elif p.get('role') == 'clock': clocks.append(p)
  else: left.append(p)
 return left + clocks, bottom, right

def builtin(meta, inst_params=None, mirror=False):
 """Symbol spec: {'body':{style,w,h,label}, 'pins':[{pin,label,template,x,y,w,h,style}], 'decors':[{decor,pin,label,x,y,w,h,style,placeholders}]}.
 Coordinates are relative to the body's top-left corner."""
 kind = meta.get('symbol', 'block'); left, bottom, right = sides(meta)
 pins, decors = [], []
 def pin(p, side, x, y, w, h):
  label, template = pin_label(meta, p, inst_params)
  if kind in ('gate', 'not', 'buf', 'const', 'slice', 'concat') or meta.get('pin_labels', {}).get(p['name']) == '': label = template = ''
  pins.append({'pin': p['name'], 'label': label, 'template': template if '%' in template else None, 'x': x, 'y': y, 'w': w, 'h': h,
               'style': stub_style(side, p.get('role') == 'clock' and side == 'L')})
  if p.get('role') == 'clock' and side == 'L':
   decors.append({'decor': 'dyn', 'pin': p['name'], 'label': '', 'x': 0, 'y': y - 1, 'w': 8, 'h': 12,
                  'style': 'shape=triangle;direction=east;fillColor=none;' + COMMON + DECO})
  if p['direction'] == 'input' and (active(p) == 'low' if p.get('role') == 'reset' else p.get('active') == 'low'):
   bx, by = (x + w - BUBBLE, y + h / 2 - BUBBLE / 2) if side == 'L' else (x + w / 2 - BUBBLE / 2, y)
   decors.append({'decor': 'neg', 'pin': p['name'], 'label': '', 'x': bx, 'y': by, 'w': BUBBLE, 'h': BUBBLE,
                  'style': 'ellipse;fillColor=#ffffff;' + COMMON + DECO})
 if kind == 'gate':
  # A gate with one (bus) input is a reduction: all bits of the bus combined (reduce_and, ...).
  g = meta.get('gate', {}); n = len(left); W, H = 100, max(2, n) * PITCH
  body = {'style': f'shape=mxgraph.electrical.logic_gates.logic_gate;operation={g.get("operation", "and")};negating={1 if g.get("negating") else 0};numInputs={n};' + BODY, 'w': W, 'h': H, 'label': ''}
  # The gate shape draws its own leads (0..20% and 80..100% of the width); the pin stubs lie on them.
  for i, p in enumerate(left): pin(p, 'L', 0, (i + 0.5) * H / n - 5, STUB, 10)
  for p in right: pin(p, 'R', W - STUB, H / 2 - 5, STUB, 10)
 elif kind in ('not', 'buf'):
  W, H = 40, 40; body = {'style': SHAPES['not'] + BODY, 'w': W, 'h': H, 'label': ''}; b = BUBBLE if kind == 'not' else 0
  for p in left: pin(p, 'L', -STUB, H / 2 - 5, STUB, 10)
  if b: decors.append({'decor': 'bubble', 'pin': None, 'label': '', 'x': W, 'y': H / 2 - BUBBLE / 2, 'w': BUBBLE, 'h': BUBBLE, 'style': 'ellipse;fillColor=#ffffff;' + COMMON + DECO})
  tip = GRID * math.ceil((W + b + GRID) / GRID)  # output tip on the grid
  for p in right: pin(p, 'R', W + b, H / 2 - 5, tip - W - b, 10)
 elif kind == 'const':
  # Sized for the longest value of this WIDTH, so editing VALUE never needs a bigger flag.
  ps = params_of(meta, inst_params); wd = ps.get('WIDTH', 1) if type(ps.get('WIDTH', 1)) == int else 1
  longest = 1 if wd == 1 else len(f"{wd}'h") + math.ceil(wd / 4)
  W, H = max(40, 2 * GRID * math.ceil((7 * longest + 18) / (2 * GRID))), 20
  body = {'style': SHAPES['const'] + BODY.replace('fontStyle=1;', 'fontStyle=0;'), 'w': W, 'h': H, 'label': body_text(meta, inst_params)}
  for p in right: pin(p, 'R', W, H / 2 - 5, STUB, 10)
 elif kind == 'mux':
  W, H = 40, 80; body = {'style': SHAPES['mux'] + BODY, 'w': W, 'h': H, 'label': ''}
  ys = [20, 60] if len(left) == 2 else [PITCH * (i + 1) for i in range(len(left))]
  for p, y in zip(left, ys): pin(p, 'L', -STUB, y - 5, STUB, 10)
  for p in right: pin(p, 'R', W, H / 2 - 5, STUB, 10)
  for p in bottom: pin(p, 'B', W / 2 - 5, H - 8, 10, STUB + 8)
 elif kind == 'expr':
  # Pin names are written inside the edges (as on a block); the text sits between the two columns of names.
  lines = (meta.get('expr') or '').split('\n'); text_w = 7 * max([len(x) for x in lines] or [1])
  lw = 7 * max([len(p['name']) for p in left] or [0]); rw = 7 * max([len(p['name']) for p in right] or [0])
  pad_l, pad_r = (lw + 8 if lw else 6), (rw + 8 if rw else 6)
  W = max(80, 2 * GRID * math.ceil((pad_l + text_w + pad_r) / (2 * GRID)))
  H = max(PITCH * (max(len(left), len(right), 1) + 1), 2 * GRID * math.ceil((14 * len(lines) + 12) / (2 * GRID)))
  body = {'style': EXPR + f'spacingLeft={pad_l};spacingRight={pad_r};', 'w': W, 'h': H, 'label': meta.get('expr', '')}
  for i, p in enumerate(left): pin(p, 'L', -STUB, PITCH * (i + 1) - 5, STUB, 10)
  for i, p in enumerate(right): pin(p, 'R', W, PITCH * (i + 1) - 5, STUB, 10)
 elif kind in ('slice', 'concat'):
  W, H = 10, 20 * max(len(left), 1); body = {'style': TAP, 'w': W, 'h': H, 'label': body_text(meta, inst_params)}
  # stubs reach the bar (the cell's centre line); tips stay on the grid at -10 and W+10
  for i, p in enumerate(left): pin(p, 'L', -10, PITCH * i + 5, 10 + W / 2, 10)
  for p in right: pin(p, 'R', W / 2, H / 2 - 5, 10 + W / 2, 10)
 else:
  qual = meta.get('qualifier', '')
  n = max(len(left), len(right), 1); H = PITCH * (n + 1)
  labels = [pin_label(meta, p, inst_params)[0] for p in left + right]
  need = len(qual) * 8 + 2 * 7 * max([len(x) for x in labels] or [0]) + 16
  W = max(80, 2 * GRID * math.ceil(need / (2 * GRID)))
  body = {'style': SHAPES['block'] + BODY, 'w': W, 'h': H, 'label': qual}
  for i, p in enumerate(left): pin(p, 'L', -STUB, (H - PITCH if p.get('role') == 'clock' else PITCH * (i + 1)) - 5, STUB, 10)
  for i, p in enumerate(right): pin(p, 'R', W, PITCH * (i + 1) - 5, STUB, 10)
  for i, p in enumerate(bottom): pin(p, 'B', W - PITCH * (i + 1) - 5, H, 10, STUB)
 W, H = body['w'], body['h']
 if kind not in ('const', 'slice', 'concat'): decors.append({'decor': 'name', 'pin': None, 'label': '%rtl_instance%', 'placeholders': '1', 'x': 0, 'y': -16, 'w': max(W, 60), 'h': 14,
                'style': 'text;align=left;verticalAlign=bottom;fontSize=10;' + DECO})
 decors.append(params_decor(meta, inst_params, H, W))
 spec = {'body': body, 'pins': pins, 'decors': [d for d in decors if d]}
 return mirror_spec(spec) if mirror else spec

def params_decor(meta, inst_params, h, w=None):
 """The parameter line under the body. With pins on the bottom edge (a reset) it is kept left of them and
 wraps (WIDTH=4 / INIT=10 on two lines) instead of running into the stub."""
 text = params_text(meta, inst_params)
 if not text: return None
 nb = len(sides(meta)[1]) if meta.get('symbol', 'block') == 'block' else 0
 room = max(40, w - PITCH * nb - 5 - 4) if nb and w else 120
 return {'decor': 'params', 'pin': None, 'label': text, 'x': 0, 'y': h + 2, 'w': room, 'h': 12,
         'style': 'text;align=left;verticalAlign=top;fontSize=9;fontColor=#555555;' + ('whiteSpace=wrap;' if nb and w else '') + DECO}

SWAP = {'left': 'right', 'right': 'left', 'east': 'west', 'west': 'east'}
def mirror_style(style, body=False):
 """Left/right mirror of a style: connection points, label side/alignment/spacing, triangle direction."""
 parts = [x for x in (style or '').split(';') if x]; out = []; shape = next((x[6:] for x in parts if x.startswith('shape=')), '')
 for x in parts:
  k, _, v = x.partition('=')
  if k == 'points':
   # left/right mirror; the drawn x is 1-y in a direction=south shape (see STUB_STYLES), y in a direction=north one
   south = 'direction=south' in (style or '') or 'direction=north' in (style or '')
   v = json.dumps([[q[0], round(1 - q[1], 6), *q[2:]] if south else [round(1 - q[0], 6), *q[1:]] for q in json.loads(v)], separators=(',', ':'))
  elif k in ('labelPosition', 'align') or (k == 'direction' and shape == 'triangle'): v = SWAP.get(v, v)
  elif k in ('spacingLeft', 'spacingRight'): k = 'spacingRight' if k == 'spacingLeft' else 'spacingLeft'
  elif k == 'flipH': continue
  out.append(f'{k}={v}' if _ == '=' else k)
 if body and shape != 'triangle' and 'flipH=1' not in (style or ''): out.append('flipH=1')
 return ';'.join(out) + ';'

def mirror_spec(spec):
 s = copy.deepcopy(spec); W = s['body']['w']
 s['body']['style'] = mirror_style(s['body']['style'], body=True)
 for c in s['pins'] + s['decors']:
  if c.get('decor') == 'name' or (c.get('decor') == 'params' and c['w'] >= W): continue   # a narrow parameter line follows the body (right of the reset)
  c['x'] = W - c['x'] - c['w']; c['style'] = mirror_style(c['style'])
 return s

def custom_path(module):
 if module not in library(): raise ValueError('Unknown component')
 return part_dir(module) / 'symbol.xml'

def custom_spec(module):
 """Spec from a registered symbol.xml (None if not registered)."""
 path = custom_path(module)
 if not path.exists(): return None
 r = E.parse(path).getroot().find('root')
 body = next(o for o in r if o.get('rtl_kind') == 'instance'); bid = body.get('id'); bc = body.find('mxCell'); bg = bc.find('mxGeometry')
 spec = {'body': {'style': bc.get('style', ''), 'w': float(bg.get('width', '100')), 'h': float(bg.get('height', '60')), 'label': None}, 'pins': [], 'decors': [], 'raw': []}
 children = {bid}; changed = True
 while changed:
  changed = False
  for o in r:
   c = o if o.tag == 'mxCell' else o.find('mxCell')
   if c is not None and c.get('parent') in children and o.get('id') not in children: children.add(o.get('id')); changed = True
 for o in r:
  if o.get('id') in (bid, '0', '1') or o.get('id') not in children or o.get('rtl_kind') == 'domain_tag': continue
  c = o if o.tag == 'mxCell' else o.find('mxCell')
  if o.get('rtl_kind') == 'pin':
   g = c.find('mxGeometry')
   spec['pins'].append({'pin': o.get('rtl_pin'), 'label': o.get('label', c.get('value', '')), 'template': o.get('rtl_label'), 'style': c.get('style', ''), 'geometry': copy.deepcopy(g),
                        'x': float(g.get('x', '0')), 'y': float(g.get('y', '0')), 'w': float(g.get('width', '10')), 'h': float(g.get('height', '10'))})
  else: spec['raw'].append(o)
 spec['bid'] = bid
 return spec

def spec_for(meta, module, inst_params=None, mirror=False):
 # A module of the file (v1.0 hierarchy) always gets the generated block: its pins follow the module's ports.
 s = None if meta.get('hier') or meta.get('symbol') == 'expr' else custom_spec(module)
 # component.json of a project part may have changed after its symbol.xml was made.
 if s is not None and meta.get('project') and sorted(p['pin'] for p in s['pins']) != sorted(p['name'] for p in meta['ports']): s = None
 if s is None: return builtin(meta, inst_params, mirror)
 s['decors'] = [d for d in [params_decor(meta, inst_params, s['body']['h'])] if d]
 return mirror_spec(s) if mirror else s

def pin_decors(p, side, x, y, w, h, W, H):
 """Clock triangle / inversion bubble of port p whose stub is at (x, y, w, h) on `side` of a W x H body."""
 out = []; mx, my = x + w / 2, y + h / 2
 if p.get('role') == 'clock':
  d, g = {'L': ('east', (0, my - 6, 8, 12)), 'R': ('west', (W - 8, my - 6, 8, 12)), 'B': ('north', (mx - 6, H - 8, 12, 8)), 'T': ('south', (mx - 6, 0, 12, 8))}[side]
  out.append(('dyn', f'shape=triangle;direction={d};fillColor=none;' + COMMON + DECO, g))
 if p['direction'] == 'input' and (active(p) == 'low' if p.get('role') == 'reset' else p.get('active') == 'low'):
  r = BUBBLE / 2; bx, by = {'L': (x + w - BUBBLE, my - r), 'R': (x, my - r), 'B': (mx - r, y), 'T': (mx - r, y + h - BUBBLE)}[side]
  out.append(('neg', 'ellipse;fillColor=#ffffff;' + COMMON + DECO, (bx, by, BUBBLE, BUBBLE)))
 return out

def _geo(o):
 g = (o if o.tag == 'mxCell' else o.find('mxCell')).find('mxGeometry'); return g, [float(g.get(k, '0')) for k in ('x', 'y', 'width', 'height')]
def _put(g, x, y, w=None, h=None):
 for k, v in (('x', x), ('y', y), ('width', w), ('height', h)):
  if v is not None: g.set(k, str(int(v)) if float(v) == int(v) else str(round(float(v), 3)))

def editable(xml):
 """The document of the shape editor; settle() undoes this. Pins can be moved (in circuits they are fixed, dragging one draws a wire).
 They lie beside the body, not in it: draw.io moves the whole group when the group is selected or pressed first. The body therefore
 stays in place. The clock triangle and inversion bubble of a pin are its children, so they move with it."""
 from adapters.drawio import root, replace_page, set_style
 f = E.fromstring(xml); r = root(xml); pins = {o.get('rtl_pin'): o for o in r if o.get('rtl_kind') == 'pin'}
 body = next(o for o in r if o.get('rtl_kind') == 'instance'); bx, by = _geo(body)[1][:2]
 # container: shapes dropped on the body belong to it and can be picked directly
 set_style(body.find('mxCell'), {'movable': '0', 'container': '1', 'collapsible': '0'})
 for o in r:
  p = pins.get(o.get('rtl_for_pin'))
  if o.get('rtl_kind') == 'decor' and p is not None:
   g, (x, y, _, _) = _geo(o); px, py = _geo(p)[1][:2]; o.find('mxCell').set('parent', p.get('id')); _put(g, x - px, y - py)
 for o in pins.values():
  c = o.find('mxCell'); g, (x, y, _, _) = _geo(o); set_style(c, {'movable': None, 'connectable': '0', 'dropTarget': '0'}); c.set('parent', '1'); _put(g, x + bx, y + by)
 # draw.io snaps corners: half steps let the tip, the middle of a 10 wide stub, reach the grid.
 for m in f.iter('mxGraphModel'): m.set('gridSize', str(GRID // 2))
 return replace_page(f, 0, r)

def settle(r, body, meta):
 """After editing: pins belong to the body again (wherever draw.io put them), are fixed, and a pin
 moved to another side of the body gets that side's stub (direction, connection point, name inside)."""
 from adapters.drawio import set_style, side_of
 set_style(body.find('mxCell'), {'movable': None, 'container': None, 'collapsible': None})
 bid = body.get('id'); _, (bx, by, W, H) = _geo(body); cells = {o.get('id'): o for o in r}; ports = {p['name']: p for p in meta['ports']}
 for o in list(r):
  if o.get('rtl_kind') != 'pin' or o.get('rtl_pin') not in ports: continue
  c = o.find('mxCell'); g, (x, y, w, h) = _geo(o); p = ports[o.get('rtl_pin')]
  up = c.get('parent')
  if up != bid:
   while up in cells and up not in ('0', '1'):
    q = cells[up]; px, py = _geo(q)[1][:2]; x += px; y += py; up = (q if q.tag == 'mxCell' else q.find('mxCell')).get('parent')
   c.set('parent', bid); x -= bx; y -= by; _put(g, x, y)
  set_style(c, {'movable': '0', 'connectable': None, 'dropTarget': None})
  mine = [q for q in r if q.get('rtl_kind') == 'decor' and q.get('rtl_for_pin') == p['name']]
  for q in mine:
   if q.find('mxCell').get('parent') == o.get('id'): qg, (qx, qy, _, _) = _geo(q); q.find('mxCell').set('parent', bid); _put(qg, qx + x, qy + y)
  old = side_of(o); mx, my = x + w / 2, y + h / 2
  if old is None: continue
  # Only a pin put clearly beside another side changes; one over the body (made larger, say) or at a corner does not.
  beside = [k for k, out in (('L', mx < 0), ('R', mx > W), ('T', my < 0), ('B', my > H)) if out]
  if len(beside) != 1 or beside[0] == old:
   # The tip stays on the grid along its side (dragging can leave it half a step off; the wire would get a small jog).
   dx, dy = (0, GRID * round(my / GRID) - my) if old in 'LR' else (GRID * round(mx / GRID) - mx, 0)
   if dx or dy:
    _put(g, x + dx, y + dy)
    for q in mine: qg, (qx, qy, _, _) = _geo(q); _put(qg, qx + dx, qy + dy)
   continue
  side = beside[0]
  tx, ty = GRID * round(mx / GRID), GRID * round(my / GRID)  # the tip stays on the grid
  x, y, w, h = {'L': (-STUB, ty - 5, STUB, 10), 'R': (W, ty - 5, STUB, 10), 'T': (tx - 5, -STUB, 10, STUB), 'B': (tx - 5, H, 10, STUB)}[side]
  _put(g, x, y, w, h); c.set('style', stub_style(side, p.get('role') == 'clock' and side == 'L'))
  for q in mine:
   if q.get('rtl_decor') in ('dyn', 'neg'): r.remove(q)
  for kind, style, (dx, dy, dw, dh) in pin_decors(p, side, x, y, w, h, W, H):
   d = E.SubElement(r, 'object', id=f'{bid}.decor-{kind}-{p["name"]}', label='', rtl_kind='decor', rtl_decor=kind, rtl_for_pin=p['name'])
   dc = E.SubElement(d, 'mxCell', parent=bid, style=style, vertex='1', connectable='0'); _put(E.SubElement(dc, 'mxGeometry', **{'as': 'geometry'}), dx, dy, dw, dh)

def register(module, xml):
 from adapters.drawio import root, instance_module
 r = root(xml); meta = library()[module]; objects = {o.get('id'): o for o in r if o.tag == 'object'}
 bodies = [o for o in objects.values() if o.get('rtl_kind') == 'instance']
 if len(bodies) != 1 or instance_module(bodies[0]) != module:
  raise ValueError('Use the generated symbol editor: exactly one matching component required')
 body = bodies[0]; bid = body.get('id'); pins = []; allowed = {bid}; settle(r, body, meta)
 for o in r:
  c = o.find('mxCell') if o.tag != 'mxCell' else o
  if c is None: continue
  if c.get('edge') == '1': raise ValueError('Symbol must not contain wires')
  if c.get('parent') == bid and o.get('rtl_kind') == 'pin': pins.append(o.get('rtl_pin')); allowed.add(o.get('id'))
 if sorted(pins) != sorted(p['name'] for p in meta['ports']): raise ValueError('All original RTL pins must be retained exactly once')
 # Keep only body and its descendants; reject unrelated shapes instead of silently dropping them.
 changed = True
 while changed:
  changed = False
  for o in r:
   c = o if o.tag == 'mxCell' else o.find('mxCell')
   if c is not None and c.get('parent') in allowed and o.get('id') not in allowed: allowed.add(o.get('id')); changed = True
 if any(o.get('id') not in allowed | {'0', '1'} for o in r): raise ValueError('Group decorations inside the component, not beside it')
 # Conventions (ANSI / IEEE 91): a circle on a pin means inversion; the clock carries the
 # dynamic-input triangle; a pin needs one fixed connection point (its tip).
 roles = {p['name']: p.get('role') for p in meta['ports']}; warnings = []
 dyn = {o.get('rtl_for_pin') for o in r if o.get('rtl_kind') == 'decor' and o.get('rtl_decor') == 'dyn'}
 for o in r:
  if o.get('rtl_kind') != 'pin': continue
  st = o.find('mxCell').get('style') or ''; n = o.get('rtl_pin')
  if 'ellipse' in st: warnings.append(f'pin {n} is drawn as a circle, which means inversion in ANSI; use a stub (shape=line)')
  if 'points=' not in st: warnings.append(f'pin {n} has no fixed connection point (points=...)')
  if roles.get(n) == 'clock' and n not in dyn and 'shape=triangle' not in st: warnings.append(f'clock pin {n} has no dynamic-input triangle')
 model = E.Element('mxGraphModel'); model.append(copy.deepcopy(r)); custom_path(module).write_text(E.tostring(model, encoding='unicode'),encoding='utf-8')
 return {'module': module, 'saved': True, 'warnings': warnings}

def version(module, mirror=False, meta=None):
 """Symbol version stored on instances (symbol_version): Check / 外観更新 compare it with the current one.
 A module of the file: a hash of its ports, so adding, removing or resizing a port asks for 外観更新."""
 if meta is not None and (meta.get('hier') or meta.get('symbol') == 'expr'):
  key = json.dumps([[p['name'], p['direction'], p['width'], p.get('role'), p.get('active')] for p in meta['ports']])
  return 'mod-' + hashlib.sha256(key.encode()).hexdigest()[:12] + ('-m' if mirror else '')
 p = custom_path(module)
 if meta is not None and meta.get('project'):
  # The user edits component.json: anything in it that is drawn asks for 外観更新, as does a new symbol.xml.
  key = json.dumps([meta['ports'], [meta.get(k) for k in ('symbol', 'qualifier', 'label', 'gate', 'pin_labels', 'pin_sides')]], sort_keys=True)
  return 'part-' + hashlib.sha256(key.encode() + (p.read_bytes() if p.exists() else b'')).hexdigest()[:12] + ('-m' if mirror else '')
 v = hashlib.sha256(p.read_bytes()).hexdigest()[:12] if p.exists() else BUILTIN
 return v + ('-m' if mirror else '')
