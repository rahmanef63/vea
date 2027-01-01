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
OVERHAUL = ('rombak|revamp|overhaul|rethink the design|reimagine the design|'
            'rethink the visual direction|rancang ulang tampilan|ubah total tampilan')
SURFACE = 'website|site|web|situs|app|aplikasi|page|halaman|ui|interface|antarmuka'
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
    ('ui-audit', REVIEW + '|evaluating', 'ui|ux|screen|screens|layar'),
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
    ('vea-support-reply', 'reply|respond|response|write back|balas|jawab|tanggapi|balasan',
     'customer|customers|client|buyer|complaint|pelanggan|pembeli|keluhan|klien'),
    ('vea-video-product', 'product|produk|app|aplikasi', 'demo|walkthrough|demonstration|demonstrasi'),
    ('vea-audio-sfx', 'sound cues|sound design|desain suara|desain bunyi'),
    ('clear-writing', 'release note|release notes|catatan rilis|release announcement|pengumuman rilis'),
    ('vea-education-lesson', 'teach|lesson|pupils|classroom|belajar|pembelajaran|pelajaran',
     'plan|design|practice|activities|kegiatan|latihan|rancang|susun'),
    ('vea-sales-discovery', 'discovery call|first meeting|initial meeting|pertemuan awal|pertemuan pertama',
     'budget|prospect|buyer|potential client|anggaran|calon klien|prospek|calon pembeli'),
    ('vea-research-interview', 'interview guide|interview script|wawancara pengguna|pedoman wawancara'),
    ('vea-growth-seo', 'google|search engine|mesin pencari', 'title|judul|intent|maksud',
     'search|searchers|find|ditemukan|pencarian|pencari'),
    ('vea-research-facts', 'news|article|berita|artikel', 'numbers|figures|angka|klaim|claims|statistics',
     'check|verify|periksa|cocokkan|verifikasi'),

    ('vea-code-frontend', 'component|components|page|app|komponen|halaman|aplikasi',
     'react|vue|svelte|jsx|typescript|tailwind|figma to code'),
    ('vea-quality-responsive', 'form|formulir|screen|layar|page|halaman',
     'test|check|test on|uji|cek|periksa', 'zoom|resizing|perbesaran|diperbesar|terpotong|overflow'),
    ('ui-audit', 'screen|interface|form|layar|antarmuka|formulir',
     'keyboard focus|trapped focus|focus trap|tab order|fokus terjebak|urutan tab'),
    ('vea-write-copy', 'call to action|ajakan|cta', 'headline|title|judul|tagline',
     'signup|sign up|register|mendaftar|daftar|course|kelas'),
    ('vea-data-funnel', 'step|stage|steps|stages|tahap|langkah', 'abandon|drop|exit|berhenti|batal',
     'conversion|purchase|registration|checkout|signup|registrasi|pendaftaran|bayar|konversi'),
    ('vea-write-humanize','draft|text|speech|email|tulisan|pidato|teks',
     'friendly|personal|warmer|conversational|hangat|akrab|ramah', 'sounds|sound|tone|voice|read aloud|nada|dibaca|terdengar'),

    # Paired task and object terms for discovery only. Keep new wording out
    # of CUES: a search suggestion must never grant permission to run a skill.
    ('clear-writing',
     'draft|paragraph|sentence|wording|article|tulisan|paragraf|kalimat|draf|artikel|'
     'memo|announcement|press release|email|text|message|note|notes|catatan|teks|pesan|pengumuman',
     'mudah dimengerti|jelas|jelaskan ulang|rapikan|koreksi|benahi|lugas|plain language|easier to read|clearer|'
     'polish|grammar|simplify|clarify|sederhanakan|perjelas|lebih jelas|mudah dipahami'),
    ('concise-output',
     'report|answer|response|document|article|meeting notes|laporan|jawaban|dokumen|artikel|notulen',
     'key points|gist|highlights|brief|shorter|condense|trim|inti|poin penting|padatkan|pendekkan|rangkum|singkat'),
    ('vea-write-humanize',
     'writing|draft|email|text|tone|copy|announcement|letter|tulisan|teks|bahasa|pesan|nada|pengumuman|surat',
     'robotic|stiff|like a person|conversational|less formal|sound natural|sounds natural|like a robot|terdengar alami|terlalu formal|kaku|seperti robot|santai|akrab|seperti ngobrol|terasa ai'),
    # Creative vocabulary is for discovery only. Keep programming callbacks
    # and unrelated uses of 'timing' out of the writing suggestions.
    ('vea-write-storytelling',
     'foreshadowing|misdirection|running gag|running gags|running joke|rule of three|rule of 3|comedic timing|comic timing|'
     'setup and payoff|setup dan payoff|setup payoff|plot twist|comedy writing|comedy sketch|sketsa komedi|'
     'cerita lucu|cerita komedi|lelucon berulang|humor berulang|timing komedi|petunjuk awal cerita'),
    ('vea-write-storytelling',
     'story|stories|anecdote|plot|storytelling|scene|joke|punchline|comedy|script|cerita|kisah|alur|komedi|lelucon|adegan|narasi|naskah|skrip',
     'callback|callbacks|aturan tiga|misdirection|red herring|open loop|payoff|twist|reveal|petunjuk|kejutan|pelesetan|humor'),
    ('vea-write-humanize', 'anti slop|antislop|anti ai slop|hapus gaya ai|hilangkan kesan ai'),
    ('vea-video-script', 'skrip|script|naskah', 'komedi|comedy|punchline|visual gag|sketsa lucu'),
    ('vea-video-script', 'skrip|script|naskah', 'sosmed|medsos|sosial media|media sosial|social media|reels|tiktok|shorts'),
    ('vea-write-copy', 'copy|copywriting|teks promosi', 'sosmed|medsos|sosial media|media sosial|social media'),
    ('vea-video-voice', 'delivery|read aloud|spoken|intonasi|ucapan|pengucapan|pembawaan',
     'jeda|punchline|komedi|timing|pause|comedy'),
    ('vea-video-edit', 'edit|potong|cut|sunting', 'reaction shot|comic timing|comedic timing|timing komedi|jeda komedi'),
    ('vea-write-storytelling',
     'story|tale|narrative|plot|cerita|kisah|dongeng|alur',
     'write|tell|craft|develop|outline|conflict|ending|turning point|tulis|ceritakan|susun|kembangkan|konflik|akhir|titik balik'),
    ('vea-write-copy',
     'landing page|sales page|ad|ads|campaign|halaman penjualan|iklan|kampanye|promosi',
     'headline|tagline|slogan|call to action|persuasive|copy|judul|ajakan|kalimat|kata kata'),
    ('vea-localize-interface',
     'labels|buttons|button|menus|error messages|app strings|label|tombol|menu|pesan kesalahan|pesan galat',
     'bahasa inggris|bahasa indonesia|alih bahasa|terjemahan|ubah bahasa|in english|in indonesian|translation|another language'),
    ('code-review',
     'kode|perubahan kode|patch|commit|repo|code|pull request|diff',
     'risiko|izin akses|celah|aman|sebelum merge|telaah|is it safe|vulnerabilities|permissions|risks|before merging|inspect'),
    ('codebase-map',
     'repo|repository|codebase|source code|kode sumber|repositori|proyek kode',
     'folder|dependencies|entry point|how it works|where to start|structure|modules|dependensi|alur|titik masuk|cara kerja|mulai dari mana|modul'),
    ('debugging',
     'error|exception|stack trace|keeps crashing|test failure|failing test|tes|uji|galat|pesan error|gagal jalan|tes gagal|sering macet',
     'why|cause|fix|diagnose|reproduce|investigate|kenapa|mengapa|penyebab|akar masalahnya|lacak|atasi|perbaiki|reproduksi'),
    ('vea-code-performance',
     'site|website|web|page|situs|halaman',
     'loads slowly|slow loading|slow to load|load faster|load time|loading time|slow|lambat|lemot|lama dibuka|lama dimuat|waktu muat|percepat'),
    ('vea-code-frontend',
     'website|web page|web app|landing page|navbar|situs|halaman web|aplikasi web|komponen',
     'code|implement|build|develop|interactive|working|kode|buatkan kode|bangun|implementasikan|interaktif|berfungsi'),
    ('vea-code-animation',
     'web|website|browser|css|javascript|button|situs|tombol',
     'animate|animated|animation|hover effect|scroll effect|transition|animasi|animasikan|bergerak|efek gulir|efek hover|transisi'),
    ('requirements',
     'fitur|produk|proyek|aplikasi|feature|product|project|app',
     'kebutuhan|batasan|ruang lingkup|definisi selesai|syarat kelulusan|harus bisa|scope|requirements|definition of done|must have|success criteria'),
    ('vea-design-ui',
     'screen|dashboard|app|interface|checkout|layar|dasbor|aplikasi|antarmuka',
     'layout|wireframe|mockup|design|user flow|empty state|tata letak|sketsa|rancang|rancangan|desain|alur pengguna|kondisi kosong'),
    ('vea-design-visual',
     'brand|campaign|cover|banner|logo|merek|kampanye|sampul|baliho',
     'composition|palette|visual identity|mood board|aesthetic|visual concept|komposisi|palet|identitas visual|nuansa|konsep visual'),
    ('vea-design-tokens',
     'spacing|colors|colours|font sizes|corner radius|jarak|warna|ukuran huruf|ukuran font|radius sudut',
     'consistent|standardize|reuse|scale|variables|system|konsisten|seragam|standarkan|pakai ulang|skala|variabel|sistem'),
    ('ui-audit',
     'site|app|form|website|navigation|situs|aplikasi|formulir|navigasi',
     'hard to use|confusing|screen reader|keyboard only|tab order|focus trap|sulit digunakan|membingungkan|pembaca layar|urutan tab|fokus keyboard'),
    ('vea-quality-responsive',
     'phone|mobile|tablet|small screen|screen sizes|hp|ponsel|layar kecil|ukuran layar',
     'layout|cut off|clipped|horizontal scroll|overlap|fits|tata letak|terpotong|kepotong|berantakan|melebar|geser ke samping|menumpuk'),
    ('vea-growth-seo',
     'google|search engines|search results|mesin pencari|hasil pencarian',
     'discoverable|visibility|indexing|appear|find my site|rank|mudah ditemukan|muncul|terindeks|peringkat|visibilitas'),
    ('vea-data-quality',
     'csv|data|spreadsheet|tabel|baris|kolom|records|rows|table|dataset',
     'missing|blank|inconsistent|outliers|duplicates|clean up|invalid|kosong|hilang|ganda|dobel|rangkap|inkonsisten|anomali|bersihkan'),
    ('vea-data-chart',
     'numbers|sales|data|trend|revenue|table|angka|penjualan|tren|pendapatan|tabel',
     'visualize|visualise|plot|bar graph|line graph|visually|visualisasikan|bagan|diagram batang|secara visual'),
    ('vea-data-funnel',
     'checkout|signup|sign up|registration|cart|onboarding|purchase|pendaftaran|daftar|keranjang|pembayaran|pembelian',
     'abandon|abandoned|leave|drop out|drop off|lose users|completion rate|batal|berhenti|keluar|ditinggalkan|gugur|menyerah'),
    ('vea-research-facts',
     'quote|statistic|claim|news|rumor|citation|kutipan|angka|berita|kabar|klaim',
     'true|accurate|reliable|evidence|original source|verify|benarkah|akurat|tepercaya|bukti|sumber asli|validasi'),
    ('vea-research-interview',
     'users|customers|participants|respondents|pengguna|pelanggan|partisipan|responden|narasumber|'
     'interviewing|talking to|speaking to|interview|ngobrol|berbincang|mewawancarai',
     'what to ask|interview guide|questions|open ended|discussion guide|pertanyaan|apa yang ditanyakan|panduan diskusi|tanya apa'),
    ('vea-research-synthesis',
     'feedback|survey responses|user research|field notes|masukan|umpan balik|jawaban survei|riset pengguna|catatan lapangan',
     'patterns|group|themes|common issues|insights|summarize|pola|kelompokkan|tema|masalah umum|temuan|rangkum'),
    ('vea-education-lesson',
     'students|class|lesson|course|siswa|murid|kelas|pelajaran|kursus',
     'learning objectives|activities|curriculum|syllabus|teaching plan|tujuan belajar|kegiatan belajar|aktivitas|kurikulum|silabus|materi'),
    ('vea-education-assessment',
     'student|students|exam|assignment|exercise|siswa|murid|ujian|tugas|latihan',
     'grading|grade|scoring|test questions|practice questions|penilaian|skor|soal|bobot nilai|cara menilai'),
    ('vea-sales-discovery',
     'buyer|prospect|potential customer|sales lead|calon pelanggan|calon klien|calon pembeli|prospek',
     'needs|qualify|budget|decision maker|pain points|kebutuhan|kualifikasi|anggaran|pengambil keputusan|kendala'),
    ('vea-sales-proposal',
     'client|customer|project|services|klien|pelanggan|proyek|jasa',
     'quote a price|quotation|price offer|pricing proposal|scope of work|penawaran|rincian harga|surat penawaran|lingkup pekerjaan'),
    ('vea-ops-handoff',
     'shift|project|team|tasks|proyek|tim|tugas|pekerjaan',
     'pass on|transfer ownership|take over|next owner|new owner|alih tanggung jawab|operan|penerus|ambil alih|pengganti|sif berikutnya'),
    ('vea-ops-sop',
     'routine|process|procedure|daily operations|rutinitas|proses|prosedur|pekerjaan harian',
     'step by step|instructions|repeatable|standardize|langkah langkah|instruksi|panduan|berulang|standarkan'),
    ('vea-support-reply',
     'complaint|angry customer|refund request|customer email|keluhan|komplain|pelanggan marah|permintaan refund|email pelanggan',
     'response|answer|reply|respond|apologize|tanggapan|jawaban|balasan|balas|tanggapi|merespons|minta maaf'),
    ('vea-support-triage',
     'tickets|complaints|support requests|customer issues|tiket|komplain|keluhan|permintaan bantuan',
     'sort|group|assign|severity|escalate|most urgent|pilah|kelompokkan|bagikan|keparahan|eskalasi|paling mendesak'),
    ('vea-video-analyze',
     'video|film|footage|rekaman',
     'break down|analyze|analyse|pacing|scene by scene|structure|uraikan|analisa|analisis|tempo|per adegan|struktur'),
    ('vea-video-audit',
     'video|final cut|rekaman',
     'quality check|playback issues|before publishing|audio sync|kontrol kualitas|sebelum tayang|sebelum diunggah|sinkronisasi suara'),
    ('vea-video-caption',
     'video|dialogue|speech|dialog|ucapan',
     'on screen text|timed text|closed captions|teks di layar|teks berjalan|teks terjemahan'),
    ('vea-video-clip',
     'video|podcast|webinar|stream|rekaman',
     'best moments|highlights|short clips|snippets|shorts|momen terbaik|bagian menarik|potongan pendek|cuplikan'),
    ('vea-video-edit',
     'footage|clips|video|klip|rekaman',
     'join|splice|remove pauses|trim|reorder|gabung|gabungkan|buang jeda|potong bagian|susun ulang'),
    ('vea-video-ffmpeg',
     'video|mp4|mov|webm',
     'compress|convert|encode|export|file size|kompres|kecilkan|ubah format|konversi|ekspor|ukuran file'),
    ('vea-video-generate',
     'video|footage|film',
     'ai prompt|from an image|from text|generator|prompt ai|dari gambar|dari teks|dari foto'),
    ('vea-video-motion',
     'logo|titles|text overlay|judul|teks',
     'fade in|slide in|spin|bounce|muncul perlahan|meluncur|berputar|memantul'),
    ('vea-video-product',
     'video|film|clip|klip',
     'product launch|app walkthrough|feature demo|peluncuran produk|cara pakai aplikasi|demo fitur'),
    ('vea-video-script',
     'video|film|youtube',
     'dialogue|spoken lines|screenplay|script|dialog|teks pembicara|skenario|naskah'),
    ('vea-video-storyboard',
     'scene|scenes|video|film|adegan',
     'shot sequence|camera angles|sequence of shots|urutan gambar|sudut kamera|urutan pengambilan gambar'),
    ('vea-video-style',
     'film|video|footage|rekaman',
     'lighting|color grading|cinematic look|framing|pencahayaan|nuansa warna|sinematik|komposisi kamera'),
    ('vea-video-voice',
     'voice|narration|narrator|suara|narasi|narator',
     'record|pronunciation|speaking pace|pauses|rekam|pelafalan|tempo bicara|jeda'),
    ('vea-audio-sfx',
     'sound|audio|suara|bunyi',
     'footsteps|whoosh|clicks|ambient sounds|door creak|langkah kaki|desir|klik|latar suasana|derit pintu'),
    ('codebase-map',
     'trace|follow|map|understand|telusuri|petakan|ikuti|lacak',
     'files|import|imports|module|calls|entry point|berkas|impor|modul|panggilan|fungsi'),
    ('code-review',
     'security|keamanan',
     'audit|review|periksa|tinjau'),
    ('debugging',
     'failure|error|fault|crash|app quits|unexpected exit|closes unexpectedly|galat|macet|kesalahan|tutup sendiri|keluar sendiri',
     'recreate|reproduce|cause|root cause|coba ulang|picu|reproduksi|penyebab|penyebabnya|akar masalahnya'),
    ('vea-localize-interface',
     'translate|translation|localisation|localization|terjemahkan|alihbahasakan|alih bahasa|lokalkan',
     'placeholder|placeholders|button|buttons|message|messages|strings|tombol|variabel|pesan|teks antarmuka'),
    ('vea-education-assessment',
     'questions|exercises|answers|soal|latihan|jawaban',
     'score|scores|points|marking|marks|grades|nilai|poin|skor|penilaian'),
    ('vea-video-voice',
     'narrator|voice|narration|voiceover|sulih suara|narator|narasi',
     'pause|pauses|stress|pronounce|emphasis|pacing|reading|jeda|berhenti|intonasi|baca|membaca|ucapkan'),
    ('vea-growth-seo',
     'google|search engines|search results|search engine|mesin pencari|hasil pencarian',
     'find|searchers|discover|ranking|title|traffic|ditemukan|dicari|peringkat|judul|pengunjung'),
    ('vea-data-funnel',
     'step|stage|steps|stages|tahap|tahapan|langkah',
     'percent|percentage|conversion|conversions|drop|drops|abandon|persen|mundur|batal|lolos|rasio'),
    ('vea-data-quality',
     'data|table|rows|records|sheet|spreadsheet|csv|tabel|kolom|baris|dataset',
     'duplicate|duplicated|repeated rows|repeated records|inconsistent units|mixed units|missing values|kosong|duplikasi|ganda|kembar|berulang|tercampur|hilang'),
    ('vea-research-facts',
     'verify|confirm|check|cross check|compare|verifikasi|cocokkan|periksa|buktikan|bandingkan',
     'statistics|source|figures|news|citations|statistik|berita|aslinya|sumber|kutipan|bukti'),
    ('vea-research-synthesis',
     'fieldwork|findings|field notes|interviews|observations|temuan|lapangan|observasi|wawancara',
     'group|codes|cluster|summarize|summarise|summarize findings|outliers|patterns|insights|kelompokkan|rangkum|pola|tema|simpulkan|menyimpang'),
    ('vea-code-animation',
     'page|web|site|panel|browser|component|situs|halaman|komponen',
     'transition|transitions|reduced motion|animation|transisi|kurangi gerakan|animasi'),
    ('vea-ops-sop',
     'process|steps|procedure|checklist|instructions|proses|langkah|prosedur|urutan|panduan',
     'nightly|daily|weekly|closing|routine|opening|standard|harian|setiap|rutin|tutup|buka|standar'),
    ('vea-video-clip',
     'podcast|interview|recording|video|rekaman|wawancara',
     'moments|clips|timestamps|extracts|highlights|momen|potongan|cuplikan|klip|menit'),
    ('vea-code-performance',
     'load|opening|render|page|site|cart|web|halaman|situs|membuka|keranjang|dimuat',
     'slowest|slowing|latency|bottleneck|timings|loading time|lambat|terlambat|latensi|lama dimuat'),
    ('requirements',
     'feature|requirement|specification|project|fitur|spesifikasi|kebutuhan|proyek',
     'scope|scope limits|definition of done|acceptance|completion|cakupan|batasan|penerimaan|selesai'),
    ('vea-video-generate',
     'prompts|prompt|generate|generator|buatkan',
     'scene|scenes|generated footage|shots|ai video|adegan|rekaman|buatan ai|video ai',
     'consistency|consistent|prompts|ai|konsisten|karakter'),
    ('vea-write-copy',
     'sell|sale|signup|sign up|offer|campaign|jual|penjualan|mendaftar|tawaran|kampanye',
     'headline|headlines|call to action|invite|invitation|tagline|judul|ajakan|ajakan bertindak|slogan'),
    ('vea-sales-discovery',
     'buyer|prospect|lead|calon pelanggan|calon klien|pembeli|prospek',
     'qualify|discovery|discover|uncover|constraints|supplier|decision|gali|kendala|pemasok|keputusan'),
    ('vea-sales-proposal',
     'quote|quotation|proposal|offer|estimate|penawaran|tawaran|proposal harga|estimasi',
     'cost|costs|deliverables|budget|pricing|price|fees|harga|biaya|serahan|anggaran|tarif',
     'scope|client|project|terms|acceptance|klien|proyek|syarat|penerimaan|cakupan'),
    ('vea-video-caption',
     'on screen|subtitle|subtitles|captions|teks layar|teks di layar|takarir',
     'timestamp|timed|timestamps|overlaps|tumpang tindih|bertanda waktu|kode waktu'),
    ('vea-quality-responsive',
     'screen|screens|page|layout|form|formulir|layar|halaman|tampilan',
     'widths|viewports|zoom|overflow|narrow|lebar|terpotong|pembesaran|meluber'),
    ('vea-design-ui',
     'screen|screens|form|forms|dashboard|app|layar|halaman|formulir|aplikasi',
     'layout|mockup|wireframe|rancang|tata letak|rancangan|design new|design the|design a',
     'empty|loading|states|error|success|kosong|memuat|gagal|berhasil|keadaan'),
    ('vea-video-audit',
     'audio|voice|sound|suara',
     'subtitle|subtitles|captions|takarir|teks',
     'sync|synchronization|timing|lag|sinkronisasi|sinkron|selaras'),
    ('vea-ops-handoff',
     'decisions|risks|pending|blockers|keputusan|risiko|tertunda|hambatan',
     'next owner|new owner|project owner|taking over|next person|replacement|successor|next shift|penerus|pengganti|pemilik baru|giliran berikutnya'),
    ('vea-design-visual',
     'poster|cover|banner|flyer|booklet|sampul|spanduk|pamflet',
     'layout|composition|hierarchy|colors|palette|komposisi|hirarki|hierarki|warna|palet'),
    ('vea-audio-sfx',
     'effects|footstep|footsteps|sound|sounds|ambience|efek suara|bunyi|langkah kaki|suara latar',
     'time|mix|sync|dialogue|dialog|track|timing|waktu|sinkron|volume'),
    ('vea-write-humanize',
     'draft|text|email|copy|voice|tone|draf|tulisan|teks|bahasa',
     'more human|sound human|less robotic|more natural|lebih alami|lebih santai'),
    ('reincarnation',
     'live|existing|current|old|aktif|saat ini|lama|sekarang',
     'site|website|interface|app|situs|tampilan|aplikasi',
     'concepts|directions|design direction|visual direction|konsep|arah desain|arah visual',
     'prototype|mockup|purwarupa|prototipe'),
    # In an existing product redesign, a prototype is an output format.
    # Require an actual surface. Generic HTML and design tasks do not qualify.
    ('reincarnation', OVERHAUL, 'app|aplikasi|site|website|situs|interface|antarmuka|halaman|web',
     'prototype|mockup|prototipe|purwarupa'),
)

STOP=set('a the for of to and in with my this on please make create me your an buat bikin tolong buatkan saya aku untuk di dari dan yang dengan agar ini jadi pakai lebih'.split())
# A weak lexical match made only of question words, connective words or
# unspecific requests to check something is not evidence for a skill.
# Apply this only to fallback hits. Keep the scoring and phrase logic intact.
GENERIC_ONLY = set((
    'what which when where who whom why whose how is are am was were be been being '
    'it its that these those there do does did has have had can could should would will '
    'some any all each every i you us him her he she they we our mine your me at if by '
    'from or but as then only into out over under about while so just check '
    'apa kapan siapa mengapa bagaimana apakah ada bisa saja cek periksa tolong '
    'ini itu saya aku kamu kami kita dia mereka di dari dan atau yang juga'
).split())

# A constraint can precede a task, or follow its subject ("X is out of
# scope"). Export these bounded patterns as data for Rust and the web.
POST_NEG = (
    # A trailing "dilarang" binds the noun(s) on its left. When followed
    # by a new target the same word is a prefix, as in "audit UI dilarang SEO".
    r"\bdilarang(?: keras)?(?:\s*$| (?:di[a-z]*|untuk|pada|dalam|oleh|bagi|karena|selama|"
    r"sampai|hingga|sementara|mulai|saat|sekarang|dulu|sama sekali)\b)|"
    r"\b(?:out of scope|outside (?:of )?(?:(?:this|our|the|your|current) )?(?:scope|task|brief)|"
    r"di luar (?:cakupan|lingkup|ruang lingkup|tugas|pekerjaan|permintaan)|"
    r"(?:tidak|tak) (?:boleh|termasuk|diizinkan|diminta|diperlukan|perlu di[a-z]+)|"
    r"(?:jangan|tidak usah|tak usah|nggak usah|tak perlu|tidak perlu) di[a-z]+|"
    r"bukan (?:tugas(?:mu|nya| kita)?|bagian|tujuan|pekerjaan)|"
    r"(?:is |are )?(?:not|isn'?t|aren'?t) (?:allowed|required|needed|requested|included|(?:your|our|the) task)|"
    r"(?:must not|mustn'?t|shouldn'?t|should not|cannot|can'?t) be|"
    r"(?:is |are )?(?:excluded|off limits|on hold|forbidden|prohibited|disallowed))\b"
)
NEG = (
    r"\b(?:no|not|without|skip|never|avoid|avoiding|omit|exclude|disallow|forbid|prohibit|disable|stop|"
    r"don'?t|doesn'?t|didn'?t|can'?t|cannot|won'?t|wouldn'?t|shouldn'?t|couldn'?t|mustn'?t|isn'?t|aren'?t|"
    r"jangan(?:lah)?|dilarang|tanpa|tidak|tak|kecuali(?:kan)?|bukan|hindari|abaikan|lewati|"
    r"nggak?|enggak?|gak|ga (?:usah|perlu|boleh)|belum perlu|belum butuh|"
    r"hold off on|leave out|leaving out|leave (?:the |this |those )?[^,.;!?]{1,96} out|"
    r"keep [^,.;!?]{1,96} out(?: of)?|leave [^,.;!?]{1,96} (?:for later|until|for another time)|"
    r"set [^,.;!?]{1,96} aside|save [^,.;!?]{1,96} for later|"
    r"defer|postpone|set aside|put off|put [^,.;!?]{1,96} on hold|hold [^,.;!?]{1,96} (?:until|pending)|"
    r"tunda|tangguhkan|sisihkan|kesampingkan|alih[- ]alih|instead of|rather than)\b|" + POST_NEG
)
# A completed subject immediately followed by a veto can be the thing
# not to produce again. "Review the existing document" alone remains valid.
EXISTING = r"\b(?:(?:sudah|telah) (?:ada|tersedia|selesai)|already (?:have|done|available|complete|exists?))\b"
FOLLOWING_VETO = r"^\s*,\s*(?:please |tolong )?(?:do not|don'?t|no need|jangan(?:lah)?|dilarang|tidak usah|tak perlu|skip)\b"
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


# Common names people use to rule out a deliverable. These are vetoes only:
# never promote a loosely named deliverable to an automatic route.
EXCLUDE = {
    'code-review': 'review of the code|review the code|security audit|audit security|audit keamanan|tinjau kode|perubahan kode',
    'ui-audit': 'accessibility audit|evaluasi layar|usability review',
    'vea-support-reply': 'reply|replying|balasan|membalas',
    'vea-support-triage': 'triase tiket|klasifikasi tiket|classify|classifying|ticket priority|prioritize tickets|memilah tiket',
    'vea-education-lesson': 'rencana mengajar|rencana mengajarnya|rencana pelajaran|lesson planning|teaching plan',
    'vea-research-synthesis': 'summary of findings|rangkuman temuan',
    'vea-sales-discovery': ('buyer discovery|buyer needs|calon pembeli|kebutuhan pembeli|pertemuan awal|first meeting|'
                            'client discovery|customer discovery|needs discovery|gali kebutuhan|'
                            'menggali kebutuhan|penggalian kebutuhan|kualifikasi prospek'),
    'vea-design-ui': 'interface design|screen design|desain antarmuka|perancangan antarmuka',
    'vea-design-tokens': 'theme variables|variabel tema|warna dan jarak|standar warna|spacing standards',
    'vea-video-motion': 'keyframes|graphic animation|animasi grafis',
    'vea-video-voice': 'narrator|narration|narator|narasi',
    'vea-video-edit': 'cut the footage|edit the footage|edit or rearrange|disunting|penyuntingan|susun ulang urutan|shot sequence',
    'vea-video-clip': 'short clips|klip singkat|potongan pendek',
    'vea-growth-seo': 'search engine|mesin pencari',
    'vea-video-generate': 'generasi video|generated footage|video ai',
    'vea-code-frontend': 'build components|membuat komponen|buat ulang komponen|buat ulang komponennya',
}


# Only continue a veto across a list of names. Do not consume a fresh
# verb such as "review kode" or "recall my last session" after a comma.
LIST_VERBS = {'audit', 'review', 'check', 'cek', 'verifikasi', 'perjelas', 'tulis',
          'rombak', 'revamp', 'explore', 'rancang', 'balas', 'reply', 'bedah',
          'potong', 'edit', 'pangkas', 'generate', 'verify'}
_LIST_NAMES = {*CUES, *(k.replace("-", " ") for k in CUES),
               *(v for terms in (*CUES.values(), *EXCLUDE.values()) for v in terms.split("|")
                 if v.split()[0] not in LIST_VERBS),
               'architecture', 'accessibility', 'stack trace', 'aksesibilitas', 'arsitektur', 'rephrase',
               'reincarnation-prototype', 'reinkarnasi-prototipe', 'grill-me', 'grill me', '/grill-me',
               'video captions', 'video subtitles', 'security audit', 'security review',
               'memory', 'memori', 'memories', 'riwayat', 'prior context',
               'something else', 'anything else', 'other things', 'hal lain', 'yang lain'}
# A verb normally starts a fresh instruction. A reviewed action title
# in a disjunction or an explicit group subject can also name a skill.
LIST_ACTIONS = {'review code', *(v for terms in (*CUES.values(), *EXCLUDE.values())
                                for v in terms.split('|') if v.split()[0] in LIST_VERBS)}
_ATOM = (r"(?:(?:the|this|my|our|your|local|private|personal|stored|persistent|saved|skill|guide|fitur|modul) ){0,4}"
         r"(?:vea-[a-z0-9-]+|" + "|".join(sorted(_LIST_NAMES)) + r")"
         r"(?: (?:skills?|guides?|saya|aku|kita|kami|pribadi|lokal)){0,2}")
_ACTION = r"(?:" + "|".join(sorted(LIST_ACTIONS)) + r")"
_NEXT_NAME = r" (?:or|atau|serta) (?:" + _ATOM + "|" + _ACTION + r")"
LIST_ITEM = (r"^\s*(?:(?:or|atau|and|dan|serta) )?" +
             r"(?:" + _ATOM + "|" + _ACTION + _NEXT_NAME + r")(?:" + _NEXT_NAME + r")*"
             r"(?: (?:please|too|either|dulu|saja|ya|for now|saat ini|kali ini|sekarang|"
             r"(?:for|in) (?:this|the) (?:task|project|request|brief)|untuk (?:tugas|proyek|permintaan) ini))?\s*$")
_UNQUOTE = str.maketrans('', '', "\"'`“”«»")
LIST_SEP = {",", "+", "&", "and", "dan", "with", "dengan"}


def clause_spans(text):
    spans=[]
    start=0
    carry=False
    list_start = 0
    # Only a later, subject-last veto needs the earlier noun list. On an
    # ordinary cold-start search, avoid compiling the full list grammar.
    # An end-of-clause anchor can succeed before a separator even though
    # it does not match the whole input. Preserve a possible subject list.
    retro = 'dilarang' in text or re.search(POST_NEG, text) or re.search(EXISTING, text)
    for sep in [*CLAUSE.finditer(text), None]:
        end=sep.start() if sep else len(text)
        clause=text[start:end]
        match=re.search(NEG,clause)
        neg=start+match.start() if match else None
        # A subject-last limit covers the preceding contiguous noun list,
        # never an earlier sentence or an unrelated imperative.
        continues = sep and sep.group() in LIST_SEP
        name = False
        if carry or (continues and retro):
            literal = clause.translate(_UNQUOTE).strip()
            name = not literal or literal in _LIST_NAMES or re.fullmatch(LIST_ITEM, literal)
        deferred = match and re.search(POST_NEG, clause)
        context = (clause.lstrip().split(' ', 1)[0] not in LIST_VERBS and re.search(EXISTING, clause)
                   and re.match(FOLLOWING_VETO, text[end:end+64]))
        if deferred or context:
            for pos in range(list_start, len(spans)):
                a, b, _ = spans[pos]
                spans[pos] = (a, b, a)
        if deferred or context or (carry and name):
            neg=start
        spans.append((start,end,neg))
        if sep:
            subject = sep.group() in {'and', 'dan'} and clause.strip() in LIST_ACTIONS
            if (not name and not subject) or not continues:
                list_start = len(spans)
            carry=neg is not None and continues
            start=sep.end()
    return spans


def strip_silent(text):
    clean, count = SILENT.subn(' ', text)
    return ' '.join(clean.split()), count > 0


def positive(text):
    text=clean(text)
    parts=[text[i:end if neg is None else neg].strip()
           for i,end,neg in clause_spans(text)]
    return ' '.join(filter(None, parts))


def exclusions(text):
    """Explicitly excluded phrases for both ranked discovery and inferred routes."""
    return [' ' + normalize(text[neg:end]) + ' '
            for _, end, neg in clause_spans(text) if neg is not None and neg < end]


def tokens(s):
    return set(normalize(s).split())-STOP-{'vea'}


def _search_hints(requested):
    """Return the strongest matching group count and literal evidence per skill."""
    padded = ' ' + normalize(requested) + ' '
    hints = {}
    for skill, *groups in SEARCH_HINTS:
        matches = [next((term for term in group.split('|') if ' ' + term + ' ' in padded), None)
                   for group in groups]
        if all(matches) and len(groups) > hints.get(skill, (0,))[0]:
            hints[skill] = len(groups), tokens(' '.join(matches))
    return hints


def names(key, item):
    return sorted({normalize(term) for term in (key, key.removeprefix('vea-'), item['id'], *item.get('aliases', []))})


def veto_names(graph):
    """Match longer names before shorter aliases embedded inside them."""
    pairs = set()
    for key, item in graph.items():
        if key == 'memory':
            continue
        # A named mode may veto its parent but is never a positive cue.
        modes = [normalize(name) for group in item.get('modes', {}).values() for name in group]
        pairs.update((term, key) for term in names(key, item) + modes)
    return sorted(pairs, key=lambda pair: (-len(pair[0]), pair))


def veto_terms(key):
    short = key.removeprefix('vea-')
    terms = set(CUES.get(short, '').split('|') + EXCLUDE.get(key, '').split('|')) - {''}
    if key == 'vea-data-quality':
        terms -= {'duplicate rows', 'duplikat'}
    return sorted(terms)


def blocked(graph, clauses):
    """Resolve aliases as units before interpreting any remaining phrases."""
    if not clauses:
        return set()
    aliases = veto_names(graph)
    denied = set()
    remainder = set()
    for clause in set(clauses):
        for name, key in aliases:
            part = ' ' + name + ' '
            if part in clause:
                denied.add(key)
                clause = clause.replace(part, ' ')
        remainder.add(clause)
    denied.update(key for key in graph if key != 'memory'
                  and any(' ' + term + ' ' in clause for term in veto_terms(key) for clause in remainder))
    # A request to prevent defects ("avoid duplicate records") can itself
    # be a data quality task. Require a direct veto for that guide.
    for clause in remainder:
        denied.update(key for key, (strength, _) in _search_hints(clause).items()
                      if strength >= 2 and key != 'vea-data-quality')
    return denied


# Discovery only. These introductory phrases describe a reminder, a gap in
# knowledge or a defect to prevent. Never relax routing or Memory permission.
# Capture only the prefix, leaving any later exclusion intact.
SEARCH_CONTEXT = re.compile(
    r"^((?:please |tolong )?(?:do not forget|don'?t forget|jangan lupa|"
    r"(?:saya |aku )?tidak tahu cara|i (?:do not|don'?t) know how) |"
    r"how (?:can|do|should) (?:i|we) avoid |"
    r"(?:cek|periksa|validasi) (?:data|tabel|csv) (?:agar|supaya) tidak ada )"
)
DATA_DEFECT = re.compile(r"^(?:duplicate (?:rows|records|values)|missing values|duplikat)\b")


def rank(graph,query,pack=''):
    cleaned = clean(query)
    context = SEARCH_CONTEXT.match(cleaned)
    if context:
        rest = cleaned[context.end():]
        if not context[0].endswith(('avoid ', 'ada ')):
            query = rest
        elif defect := DATA_DEFECT.match(rest):
            # Keep this hint local to discovery, outside global routing cues.
            query = 'data quality' + rest[defect.end():]
    clean_query = clean(query).strip('.,;!? ')
    requested = positive(query)
    focus, terms = media_match(requested) if not CLAUSE.search(clean_query) else (None, [])
    if focus == '':
        return []
    hints = _search_hints(requested)
    if focus:
        # Supply the same concept evidence as a search hint, without altering
        # the posting frequencies or promoting a keyword to a global cue.
        hints[focus] = len(terms), tokens(' '.join(terms))
    # Excluded words must not score as lexical hits or phrases either.
    # Preserve the original word boundaries for non-negated requests.
    negatives = exclusions(clean_query)
    rows = _rank(graph, requested if negatives else query, pack, hints)
    denied = blocked(graph, negatives)
    padded = ' ' + normalize(requested) + ' '
    # Once a complete match exists, a lone shared token isn't a useful
    # alternative. Under a constraint abstain instead of guessing by overlap.
    supported = [r for r in rows if r['cue'] or r['skill'] in hints or any(
        ' ' + term + ' ' in padded for term in names(r['skill'], graph[r['skill']]))]
    if supported or negatives:
        rows = [r for r in supported if r['skill'] not in denied]
    else:
        minimum = 2 if len(tokens(requested)) > 2 else 1
        rows = [r for r in rows if len(set(r['matched']) - GENERIC_ONLY) >= minimum]
    # A bounded redesign uses HTML as a format. Do not suggest building
    # the app unless the user also asked for frontend work by name.
    if prototype_limited(requested):
        rows = [row for row in rows if row['skill'] != 'vea-code-frontend']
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
        if k=='reincarnation' and k not in hints and not _new_direction(q):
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
    r'(?:standalone|self[ -]contained) html(?: only)?|(?:prototipe|purwarupa|mockup)(?: html)? saja)\b'
)


PROTOTYPE_NOUN = 'prototype|mockup|prototipe|purwarupa'


def prototype_limited(requested):
    """A prototype is a format constraint, not permission to choose a guide."""
    if not PROTOTYPE_ONLY.search(requested):
        return False
    q = normalize(requested)
    words = set(q.split())
    return 'frontend' not in words and (
        bool(words.intersection(PROTOTYPE_NOUN.split('|'))) or _new_direction(q))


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
        if bounded or prototype_limited(requested):
            text = PROTOTYPE_ONLY.sub(' ', text)
    clauses=clause_spans(text)
    if len(clauses)>16:
        return []
    chosen=[]
    for start,end,neg in clauses:
        clause=text[start:end if neg is None else neg]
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
