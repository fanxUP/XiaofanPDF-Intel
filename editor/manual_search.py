"""Find literal text in the current guide, keeping offsets into the original strings."""
from unicodedata import normalize, combining


def fold(text):
    chars, offsets = [], []
    for i, char in enumerate(text):
        for c in normalize('NFKD',char.casefold()):
            if not c.isspace() and not combining(c):
                chars.append(c)
                offsets.append(i)
    return ''.join(chars), offsets


def fields(chapter):
    title, sections = chapter
    yield title
    for kind,*parts in sections:
        if kind == '=':
            for key,value in parts:
                yield key
                yield value
        else:
            yield parts[-1]


def build_index(chapters):
    return [(n,j,text,*fold(text)) for n,chapter in enumerate(chapters,1)
            for j,text in enumerate(fields(chapter))]


def matches(index, query):
    term = fold(query)[0]
    if not term:
        return
    for n,j,text,normalized,offsets in index:
        start = normalized.find(term)
        while start != -1:
            left = offsets[start]
            right = offsets[start+len(term)-1]+1
            while right<len(text) and combining(text[right]):
                right+=1
            yield n,j,left,right,text
            start = normalized.find(term,start+len(term))

