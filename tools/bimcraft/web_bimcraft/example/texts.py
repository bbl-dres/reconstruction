"""Visible texts of the web release: names of rooms, elements and kinds of evidence. web_bimcraft.py applies these rules at output; fill KINDS for the sources of this building."""
import re

CLOSED = 'Not public'                                                       # every room with Public = false: no use, no person
NEUTRAL = {'light-fixture': 'Lamp', 'floor-finish': 'Floor finish', 'door': 'Door', 'window': 'Window', 'ceiling': 'Ceiling', 'wall-finish': 'Wall finish', 'skirting': 'Skirting', 'ornament': 'Ornament', 'wall-ornament': 'Ornament', 'ceiling-ornament': 'Ornament'}      # furnishing in closed rooms, by category
KINDS = [(r'sketch|XX-S001', 'sketch with plans and section'), (r'XX-S002', 'survey')]      # words in a source -> kind of evidence that visitors read


ORIGINAL = {}                                                               # room number in the model -> name on the plan, exactly as written, in its language; only for public rooms


def room(number, name, public, level): return name if public else CLOSED
def number(n): return 'n/a'                                                 # number on the door or plan; n/a when the numbers are our own
def cap(t): return t[:1].upper() + t[1:]
def clean(t): return cap(re.sub(r'\s*\(.*$|^neutral ', '', t.strip(' ,;:')).strip(' ,;:'))


def split(part):
    """(thing, place, whole text in small letters) of a part text: 'thing, place or note', 'ground: surface'."""
    p = part.strip(); m = re.match(r'ground: (.*)', p)
    return (clean(m[1]), '', p.lower()) if m else (clean(re.split('[,;]', p)[0]), '', p.lower())


def family(t): return cap(re.sub(r'^XX[_ ]', '', t).replace('_', ' '))      # name of a native family without the prefix
def species(part): return 'unknown'                                         # species of a plant as the inventory names it


def sources(t, method):
    """The kind of evidence, without record numbers or file names."""
    o = [name for k, name in KINDS if re.search(k, t or '', re.I)][:4]
    if o and method != 'placeholder': return ('Inferred from ' if method == 'inferred' else 'Read from ') + ', '.join(o)
    return 'Assumed, no direct evidence' if method in ('inferred', 'placeholder') else 'Reconstruction from documentary evidence'
