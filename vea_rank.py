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
    'reincarnation':('rombak tampilan|rombak desain|rombak website|rombak situs|revamp website|revamp the website|'
                     'website revamp|new design direction|new design concepts|arah desain baru|'
                     'konsep desain baru|explore desain baru|eksplorasi desain baru|reinkarnasi|reincarnation'),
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

# Search vocabulary only. A row requires one alternative from *each* group,
# in any order. Keep ambiguous terms (e.g. ticket, page, chart) contextual.
# Unlike CUES, these associations never nominate a skill for automatic use.
FOOTAGE = 'video|footage|rekaman|clip|klip'
FORMS = 'form|forms|formulir'
WEB_UI = FORMS + '|page|halaman|layar|checkout|interface|antarmuka|tampilan'
OVERHAUL = 'rombak|revamp|overhaul'
SURFACE = 'website|web|situs|app|aplikasi|page|halaman|tampilan|desain|design|ui|interface|antarmuka'
TICKETS = 'ticket|tickets|tiket'
REVIEW = 'check|review|inspect|audit|cek|periksa|tinjau|meninjau|evaluasi|assess|evaluate|nilai'
SEARCH_HINTS = (
    # Use paired intent and domain vocabulary only for discovery, never planning.
    ('vea-video-product', FOOTAGE, 'demo|demonstrasi|produk|product|unboxing|showcase'),
    ('vea-sales-proposal', 'sponsor|sponsorship|sponsoring|kemitraan|partnership',
     'offer|proposal|pitch|deck|tawaran|penawaran|kerja sama|kerjasama'),
    ('vea-data-funnel', 'tahap|tahapan|langkah|stage|step|steps|journey',
     'drop off|drop offs|abandon|abandonment|batal|berhenti|gagal|gugur|lolos|konversi'),
    ('vea-research-facts', 'check|verify|validate|cross check|cek|periksa|verifikasi|pastikan',
     'claim|claims|statement|statements|references|klaim|pernyataan|referensi|kebenaran'),
    ('vea-education-assessment', 'multiple choice|mark scheme|answer key|pilihan ganda|kunci jawaban|soal latihan'),
    ('vea-ops-sop', 'operating instructions|operating procedure|operating procedures|prosedur operasional|panduan operasional'),
    ('clear-writing', 'simplify|clarify|sederhanakan|perjelas|lebih jelas|mudah dipahami',
     'memo|announcement|press release|email|text|message|note|notes|catatan|teks|pesan|pengumuman|kalimat'),
    ('ui-audit', REVIEW, WEB_UI, 'navigation|usability|accessibility|navigasi|keterbacaan|aksesibilitas'),
    ('vea-video-clip', 'reel|cuplikan|klip',
     'highlight|highlights|interview|wawancara|video|instagram|social media|media sosial|short|pendek|obrolan|podcast|momen|excerpt'),
    ('vea-video-audit', FOOTAGE, REVIEW),
    ('vea-video-motion', 'animate|animated|animating|animation|animasi|animasikan|menganimasikan|gerakkan|bergerak',
     'chart|charts|graph|graphs|diagram|grafik|bagan|infographic|infografik|logo|teks|text|lower third|judul|title|overlay'),
    ('vea-video-edit', FOOTAGE,
     'edit|editing|crop|cropping|reframe|reframing|resize|sunting|pangkas|bingkai ulang|ubah rasio|ubah ukuran'),
    ('vea-video-edit', FOOTAGE, 'ubah|ganti|sesuaikan|convert|change|edit',
     'vertical|vertikal|portrait|potret|landscape|horizontal|9 16|16 9'),
    ('vea-video-voice', 'narasi|narator|narrator|voiceover|voice over|pengisi suara'),
    ('vea-code-frontend', FORMS + '|page|halaman|layar',
     'signup|sign up|register|registration|pendaftaran|registrasi|login|masuk|checkout|pembayaran|'
     'booking|pemesanan|reservasi'),
    ('vea-code-frontend', FORMS, 'accessible|aksesibel|html|web|implement|implementasi'),
    ('code-review', 'code|kode|diff|patch|pull request|pr|commit|backend', REVIEW),
    ('vea-data-quality', 'reconcile|reconciling|reconciliation|rekonsiliasi|direkonsiliasi|mencocokkan|cocokkan',
     'data|sales|penjualan|refund|refunds|pengembalian dana|transaksi|transactions|orders|pesanan|records|laporan|csv'),
    ('vea-write-copy', 'copy|copywriting|teks', 'trial|uji coba|offer|penawaran|promo|promosi|iklan'),
    ('vea-write-storytelling', 'story|stories|cerita|kisah|narasi', 'customer|customers|client|pelanggan|klien|pengguna'),
    ('vea-design-tokens', 'contrast|kontras', 'button|buttons|tombol|warna|color|colors|colour|colours|teks|text'),
    ('ui-audit', REVIEW, WEB_UI),
    ('ui-audit', REVIEW, 'ui|ux'),
    ('vea-localize-interface', 'translate|localize|localise|terjemahkan|lokalisasi', WEB_UI),
    ('vea-design-visual', 'poster|posters|flyer|flyers|selebaran|pamflet|spanduk'),
    ('vea-research-synthesis', 'interview|interviews|wawancara|transcript|transcripts|transkrip',
     'summarize|summarise|summary|synthesize|themes|findings|rangkum|merangkum|ringkas|ringkasan|rangkuman|temuan|simpulkan'),
    ('vea-education-lesson', 'teach|teaching|ajarkan|ajarin|mengajar|mengajarkan|pelajari|pembelajaran'),
    ('vea-sales-discovery', 'prospect|prospects|prospek|calon pelanggan|calon pembeli|calon klien|potential client|buyer|prospective|lead',
     'call|meeting|agenda|discussion|pertemuan|rapat|diskusi|panggilan'),
    ('vea-support-triage', TICKETS, 'support|bantuan|layanan'),
    ('vea-support-reply', TICKETS, 'reply|respond|answer|balas|jawab|tanggapi'),
    ('vea-support-triage', TICKETS + '|support|bantuan|keluhan|complaint|complaints',
     'triage|triase|prioritize|prioritise|priority|priorities|classify|prioritas|prioritaskan|urutkan|klasifikasikan|categorize|categorise|urgency|urgensi'),
    ('vea-ops-sop', 'checklist|checklists|daftar periksa|daftar cek|ceklis|daftar tilik'),
)

STOP=set('a the for of to and in with my this on please make create me your an buat bikin tolong buatkan saya aku untuk di dari dan yang dengan agar ini jadi pakai lebih'.split())
NEG=r"\b(?:no|not|without|skip|never|avoid|avoiding|omit|exclude|disable|stop|don'?t|doesn'?t|didn'?t|can'?t|cannot|won'?t|wouldn'?t|shouldn'?t|couldn'?t|mustn'?t|isn'?t|aren'?t|jangan|tanpa|tidak|tak|kecuali|bukan|hindari)\b"
SILENT=re.compile(r'\b(?:silent|tanpa suara|tanpa audio|no audio|without audio)\b')
CLAUSE=re.compile(r'[,;.!?+&\n]|\b(?:and|dan|lalu|then|dengan|with|but|tapi|namun)\b')


# First specific deliverable wins within one positive clause. An empty target
# means the request needs clarification. Never infer dubbing vs. subtitles.
_VIDEO = 'video|videos|footage|rekaman'
_TRANSLATE = 'translate|translation|localize|localise|terjemahkan|terjemahan|lokalisasi'
_CAPTIONS = 'subtitle|subtitles|caption|captions|takarir|srt|webvtt'
_EXPLAIN = 'explainer|penjelasan|penjelas|eksplainer'
_PRODUCT = 'product|produk|demo|demonstrasi|saas|cli|aplikasi|app'
MEDIA_RULES = (
    ('ui-audit', _VIDEO, REVIEW, 'ui|ux|interface|antarmuka|aksesibilitas|accessibility'),
    ('ui-audit', 'review ui|review ux'),
    ('code-review', _VIDEO, 'code review|review kode|review code|audit code|audit kode'),
    ('vea-localize-interface', _VIDEO, _TRANSLATE, 'interface|antarmuka|ui|page|halaman', 'labels|label|button|tombol'),
    ('vea-video-caption', _VIDEO, _TRANSLATE, _CAPTIONS),
    ('vea-video-caption', _TRANSLATE, 'subtitle|subtitles|takarir|srt|webvtt'),
    ('vea-video-voice', _TRANSLATE, 'voiceover|voice over|dubbing|sulih suara'),
    ('vea-localize-interface', _VIDEO, _TRANSLATE, 'interface|antarmuka|ui|page|halaman'),
    ('', _VIDEO, _TRANSLATE),
    ('', 'presentation|presentasi|slides|slide deck', 'product|produk|demo|explainer|video|videos'),
    ('vea-video-clip', _VIDEO, 'shorts|reels|potong video', _PRODUCT + '|' + _EXPLAIN),
    ('vea-video-audit', _VIDEO, REVIEW, _PRODUCT + '|' + _EXPLAIN + '|export|ekspor'),
    ('vea-video-script', _VIDEO, 'script|naskah|skrip', _PRODUCT + '|' + _EXPLAIN),
    ('vea-video-edit', _VIDEO, 'edit|editing|sunting|trim|pangkas', _PRODUCT + '|' + _EXPLAIN),
    ('vea-video-caption', _VIDEO, _CAPTIONS, _PRODUCT + '|' + _EXPLAIN),
    ('vea-video-motion', _VIDEO, 'motion graphics|grafis gerak', _EXPLAIN),
    ('vea-video-voice', _VIDEO, 'voiceover|voice over|sulih suara', _PRODUCT + '|' + _EXPLAIN),
    ('vea-video-storyboard', _VIDEO, 'storyboard|shot list|papan cerita', _PRODUCT + '|' + _EXPLAIN),
    ('vea-video-ffmpeg', _VIDEO, _EXPLAIN, 'ffmpeg'),
    ('vea-video-product', _VIDEO, _PRODUCT, _EXPLAIN),
    ('vea-video-generate', _VIDEO, _EXPLAIN, 'generate video|video generation|text to video'),
    ('vea-code-animation', _VIDEO, _EXPLAIN, 'using code|pakai kode|in code'),
    ('vea-video-product', _VIDEO, 'demo|demonstrasi'),
    ('vea-video-storyboard', _VIDEO + '|animation|animasi', _EXPLAIN),
)


def media_match(text):
    if CLAUSE.search(clean(text).strip('.,;!? ')):
        return None, []
    padded = ' ' + normalize(text) + ' '
    for target, *groups in MEDIA_RULES:
        terms = [next((term for term in group.split('|') if ' ' + term + ' ' in padded), None)
                 for group in groups]
        if all(terms):
            return target, terms
    return None, []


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


def _search_hints(query):
    """Return the strongest matching group count and literal evidence per skill."""
    padded = ' ' + normalize(positive(query)) + ' '
    hints = {}
    for skill, *groups in SEARCH_HINTS:
        matches = [next((term for term in group.split('|') if ' ' + term + ' ' in padded), None)
                   for group in groups]
        if all(matches) and len(groups) > hints.get(skill, (0,))[0]:
            hints[skill] = len(groups), tokens(' '.join(matches))
    return hints


def rank(graph,query,pack=''):
    clean_query = clean(query).strip('.,;!? ')
    focus, terms = media_match(positive(query)) if not CLAUSE.search(clean_query) else (None, [])
    if focus == '':
        return []
    hints = _search_hints(query)
    if focus:
        # Supply the same concept evidence as a search hint, without altering
        # the posting frequencies or promoting a keyword to a global cue.
        hints[focus] = len(terms), tokens(' '.join(terms))
    rows = _rank(graph, query, pack, hints)
    if focus is None:
        return rows
    return [r for r in rows if r['skill'] == focus or
            (not r['skill'].startswith('vea-video-') and r['skill'] != 'vea-localize-interface')]


def _new_direction(q):
    """Reincarnation needs an explicit overhaul request. Words like website or design are not one."""
    padded = ' ' + q + ' '
    has = lambda terms: any(' ' + term + ' ' in padded for term in terms.split('|'))
    return has(CUES['reincarnation']) or has(OVERHAUL) and has(SURFACE)


def _rank(graph,query,pack,hints):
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
        if k=='reincarnation' and not _new_direction(q):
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
        hits=rarity.keys() & posting.keys()
        strength,evidence=hints.get(k,(0,set()))
        if hits or strength:
            total=sum(rarity[w]*posting[w] for w in hits)
            # Treat each independent concept as one phrase word. Don't count
            # overlapping lexical and semantic matches twice.
            score=total*len(hits)//len(words)+200*(n+1)*max(phrase[k],strength)
            scores.append(dict(skill=k,score=score,matched=sorted(hits | evidence),cue=phrase[k]))
    return sorted(scores,key=lambda x:(-x['score'],x['skill']))


# Match only a bounded prototype request. Bare HTML is still a frontend cue.
PROTOTYPE_ONLY = re.compile(
    r'\b(?:(?:self[ -]contained )?(?:html )?(?:prototype|mockup)[ -]only'
    r'(?: (?:self[ -]contained |standalone )?html)?|(?:prototype|mockup) html only|'
    r'(?:standalone|self[ -]contained) html(?: only)?|(?:prototipe|mockup)(?: html)? saja)\b'
)


def intents(graph,text):
    """One unambiguous, explicit cue per positive clause. Fail closed on negatives."""
    if len(text)>4096:
        return []
    text=clean(text)
    # In an explicit redesign brief, HTML in the output limit is a format.
    # Remove just that phrase when inferring intent, even after a comma.
    # Keep the original brief, search scores and any separate requests intact.
    bounded = False
    if PROTOTYPE_ONLY.search(text):
        requested = positive(text)
        bounded = bool(PROTOTYPE_ONLY.search(requested)) and _new_direction(normalize(requested))
        if bounded:
            text = PROTOTYPE_ONLY.sub(' ', text)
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
        focus, _ = media_match(clause)
        if focus is not None:
            if focus and focus not in chosen:
                chosen.append(focus)
            continue
        rows=_rank(graph,clause,'',{})
        candidates=[r for r in rows if r['cue']]
        if not candidates and bounded and _new_direction(normalize(clause)):
            # e.g. "revamp my existing website" has no contiguous phrase cue.
            candidates = [r for r in rows if r['skill'] == 'reincarnation']
        if not candidates:
            continue
        first=candidates[0]
        if len(candidates)>1 and (first['cue']<=candidates[1]['cue'] or
                                 4*first['score']<5*candidates[1]['score']):
            return []
        if first['skill'] not in chosen:
            chosen.append(first['skill'])
    return chosen
