"""Deterministic bilingual discovery. Recommendations cannot open private memory."""
from collections import Counter
import re
import unicodedata

# Short discriminators complement the catalog. Domain names alone are weak evidence.
CUES = {
    'clear-writing':'tulis ulang|perjelas kalimat|rewrite|proofread',
    'code-review':'review pr|pull request|code review|review kode',
    'codebase-map':'peta repo|arsitektur repo|dependency graph|map the repo',
    'concise-output':'persingkat|ringkas|summarize|shorten',
    'debugging':'debug|root cause|akar masalah|bug|crash',
    'requirements':'prd|acceptance criteria|kriteria penerimaan|spesifikasi',
    'ui-audit':'audit ui|audit ux|audit aksesibilitas|cek aksesibilitas|wcag|ui audit',
    'audio-sfx':'efek suara|sound effects|sfx',
    'code-animation':'animasi kode|animation code|canvas|svg animation|animasi svg',
    'code-frontend':'frontend|html|css|implementasi web',
    'code-performance':'core web vitals|performa web|page speed|lcp',
    'data-chart':'grafik|chart|visualisasi data',
    'data-funnel':'funnel|dropoff|konversi pengguna|conversion rate',
    'data-quality':'kualitas data|duplikat|data quality|audit csv|duplicate rows',
    'design-tokens':'design tokens|token desain|skala tipografi|spacing scale',
    'design-ui':'desain ui|ui design|desain layar|rancang antarmuka',
    'design-visual':'arah visual|art direction|visual direction|palet warna',
    'education-assessment':'rubrik|rubric|kuis|quiz|soal ujian',
    'education-lesson':'rencana belajar|lesson plan|modul ajar',
    'growth-seo':'seo|meta tags|metadata pencarian',
    'localize-interface':'terjemahkan|lokalisasi|localize|i18n|translate',
    'ops-handoff':'serah terima|handover|handoff',
    'ops-sop':'sop|runbook|prosedur kerja',
    'quality-responsive':'responsif|responsive|mobile overflow',
    'research-facts':'cek fakta|fact check|verifikasi sumber|verify sources',
    'research-interview':'panduan wawancara|pertanyaan wawancara|interview questions',
    'research-synthesis':'sintesis|synthesis|tema wawancara',
    'sales-discovery':'prospek|sales discovery|discovery call',
    'sales-proposal':'proposal|penawaran sponsor',
    'support-reply':'balas tiket|balas pelanggan|reply to customer|support reply',
    'support-triage':'triase|ticket triage|prioritas tiket',
    'video-analyze':'bedah video|shot breakdown|analisis video',
    'video-audit':'audit video|video qc|cek video',
    'video-caption':'subtitle|subtitles|captions|takarir|srt|webvtt',
    'video-clip':'youtube shorts|reels|potong video|klip pendek',
    'video-edit':'edit video|video editing|rough cut|pangkas jeda',
    'video-ffmpeg':'ffmpeg|transcode|enkode',
    'video-generate':'text to video|video generation|generate video',
    'video-motion':'motion graphics|keyframe|grafis gerak',
    'video-product':'video produk|product promo|launch video',
    'video-script':'naskah video|video script|skrip video',
    'video-storyboard':'storyboard|shot list|papan cerita',
    'video-style':'gaya video|film style|gaya sinematik',
    'video-voice':'voice over|voiceover|sulih suara',
    'write-copy':'copywriting|cta|teks promosi|page copy',
    'write-humanize':'humanize|humanizer|manusiawi|lebih natural|luwes',
    'write-storytelling':'storytelling|alur cerita|story arc'
}
STOP=set('a the for of to and in with my this on please make create me your an buat bikin tolong buatkan saya aku untuk di dari dan yang dengan agar ini jadi pakai lebih'.split())
NEG=r"\b(?:no|not|without|skip|never|avoid|avoiding|omit|exclude|disable|stop|don'?t|doesn'?t|didn'?t|can'?t|cannot|won'?t|wouldn'?t|shouldn'?t|couldn'?t|mustn'?t|isn'?t|aren'?t|jangan|tanpa|tidak|tak|kecuali|bukan|hindari)\b"
SILENT=re.compile(r'\b(?:silent|tanpa suara|tanpa audio|no audio|without audio)\b')
CLAUSE=re.compile(r'[,;.!?+&\n]|\b(?:and|dan|lalu|then|dengan|with|but|tapi|namun)\b')


def normalize(text):
    return ' '.join(re.findall(r'[^\W_]+',unicodedata.normalize('NFKC',text).casefold()))


def clean(text):
    return ' '.join(unicodedata.normalize('NFKC',text).replace('\u2019',"'").replace('\u2018',"'").casefold().split())


def clause_spans(text):
    spans=[]
    start=0
    for sep in CLAUSE.finditer(text):
        clause=text[start:sep.start()]
        match=re.search(NEG,clause)
        spans.append((start,sep.start(),start+match.start() if match else None))
        start=sep.end()
    clause=text[start:]
    match=re.search(NEG,clause)
    spans.append((start,len(text),start+match.start() if match else None))
    return spans


def strip_silent(text):
    clean, count = SILENT.subn(' ', text)
    return ' '.join(clean.split()), count > 0


def positive(text):
    parts=[]
    for clause in CLAUSE.split(clean(text)):
        match=re.search(NEG,clause)
        if match:
            clause=clause[:match.start()]
        clause=clause.strip()
        if clause:
            parts.append(clause)
    return ' '.join(parts)


def tokens(s):
    return set(normalize(s).split())-STOP-{'vea'}


def rank(graph,query,pack=''):
    q=normalize(query)
    words=tokens(q)
    if not words:
        return []
    postings={}
    freq=Counter()
    phrase={}
    for k,row in sorted(graph.items()):
        if k=='memory' or pack and pack not in row['packs']:
            continue
        cues=CUES.get(k.removeprefix('vea-'),'').split('|')
        fields=[(1,row['description']),(3,' '.join(row['tags'])),(5,' '.join([k,*row['aliases']])),(6,' '.join(cues))]
        postings[k]={w:weight for weight,value in fields for w in tokens(value)}
        freq.update(postings[k].keys())
        phrase[k]=max((len(c.split()) for c in cues if c and ' '+c+' ' in ' '+q+' '),default=0)
    n=len(postings)
    rarity={w:100*(n+1)//(1+freq[w]) for w in words if freq[w]}
    scores=[]
    for k,posting in postings.items():
        hits=sorted(rarity.keys() & posting.keys())
        if hits:
            total=sum(rarity[w]*posting[w] for w in hits)
            score=total*len(hits)//len(words)+200*(n+1)*phrase[k]
            scores.append(dict(skill=k,score=score,matched=hits,cue=phrase[k]))
    return sorted(scores,key=lambda x:(-x['score'],x['skill']))


def intents(graph,text):
    """One unambiguous, explicit cue per positive clause. Fail closed on negatives."""
    if len(text)>4096:
        return []
    text=clean(text)
    clauses=CLAUSE.split(text)
    if len(clauses)>16:
        return []
    chosen=[]
    for clause in clauses:
        match=re.search(NEG,clause)
        if match:
            clause=clause[:match.start()]
        if not clause.strip():
            continue
        rows=rank(graph,clause)
        candidates=[r for r in rows if r['cue']]
        if not candidates:
            continue
        first=candidates[0]
        if len(candidates)>1 and (first['cue']<=candidates[1]['cue'] or
                                 4*first['score']<5*candidates[1]['score']):
            return []
        if first['skill'] not in chosen:
            chosen.append(first['skill'])
    return chosen
