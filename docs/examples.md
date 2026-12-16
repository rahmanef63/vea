# Worked examples

These fictional briefs illustrate expected outputs. The CLI prints a plan. Your agent performs and verifies the work. Each example is also available using `vea examples NAME` or the vea_examples MCP tool.

## Build a course landing page

Build a mobile-first registration page for a free 45-minute workshop. The form accepts an email address. Include loading, duplicate and success states.

Buat halaman pendaftaran workshop gratis 45 menit untuk ponsel. Form hanya meminta email. Sertakan kondisi memuat, email duplikat, dan sukses.

~~~sh
vea plan --recipe website
~~~

**Example output**

Reserve a seat → Registering… → Check your inbox for the workshop link. If the same email returns, offer to resend the link.

**Check**

Submit twice, tab through the form and check the longest message at 320 px. One address should reserve one seat.

[Inspect this plan](https://vea.manef.dev/#planner/website)

## Animate a product launch

Plan a silent 30-second vertical demo of a photo organizer. Animate the sorting action in code at 30 fps using approved assets. Exclude narration and sound.

Buat demo vertikal tanpa suara selama 30 detik untuk aplikasi pengelola foto. Animasikan proses sortir dengan kode pada 30 fps menggunakan aset yang diizinkan.

~~~sh
vea plan --recipe video --renderer code --exclude vea-video-voice --exclude vea-audio-sfx
~~~

**Example output**

Frames 0–149 show an unsorted album. At 150–689, files group by month. Hold the organized view and export action through frame 899.

**Check**

Verify 900 frames, no audio stream and a legible final action. Recheck frames 149, 150, 689 and 690.

[Inspect this plan](https://vea.manef.dev/#planner/video)

## Cut a captioned short

Extract a standalone vertical clip from an approved tutorial. The question starts at 02:10 and the answer ends at 02:38. Keep the qualification at 02:35.

Potong tutorial yang sudah diizinkan dari 02:10 sampai 02:38 untuk video vertikal. Pertahankan catatan penting di 02:35 dan sinkronkan teks.

~~~sh
vea plan --recipe shorts
~~~

**Example output**

Source 02:10–02:38 becomes a 28-second clip. The qualification starts at 00:25 on the new timeline.

**Check**

Compare the final three seconds against the original. Inspect subtitle placement with platform controls visible.

[Inspect this plan](https://vea.manef.dev/#planner/shorts)

## Rewrite a trial offer

Replace generic homepage copy with one concrete offer. The trial lasts 14 days, needs no card and ends automatically. Do not invent customer results.

Tulis ulang penawaran uji coba 14 hari. Pendaftaran tanpa kartu dan akses berakhir otomatis. Jangan membuat klaim hasil pelanggan.

~~~sh
vea plan --recipe copy
~~~

**Example output**

Try the full workspace for 14 days. No card required. Access ends automatically. Start my trial.

**Check**

Check the duration, card requirement, expiration and destination of the button against the brief.

[Inspect this plan](https://vea.manef.dev/#planner/copy)

## Review a pagination change

Review a change from offset < total to offset <= total in a paginated exporter. Assume offset starts at zero and pages contain 50 rows. Report reproducible issues only.

Tinjau perubahan offset < total menjadi offset <= total. Offset mulai dari nol dan ada 50 baris per halaman. Laporkan masalah yang bisa direproduksi.

~~~sh
vea plan --recipe review
~~~

**Example output**

With 100 rows, the loop now requests offsets 0, 50 and 100. The last request is empty. With zero rows it also requests a page.

**Check**

Test totals 0, 49, 50, 51 and 100. Confirm the API contract before judging the impact.

[Inspect this plan](https://vea.manef.dev/#planner/review)

## Fix a crowded mobile page

Redesign a workflow library where visitors scroll past a study to find the first useful action. Keep benchmark links, keyboard access and a 320 px layout.

Desain ulang katalog alur kerja agar pilihan tugas langsung terlihat. Pertahankan akses ke benchmark, navigasi keyboard, dan tampilan 320 px.

~~~sh
vea plan --recipe redesign
~~~

**Example output**

Start with a task picker. Keep the chosen task and its command together. Move research into Results. On small screens expand step details beside the selected step.

**Check**

Measure the first action position before and after. Select a task with the keyboard. Check focus, zoom and overflow in both themes.

[Inspect this plan](https://vea.manef.dev/#planner/redesign)

## Find checkout drop-off

Audit a closed seven-day funnel. Out of 120 unique visitors, 72 started checkout and 36 paid. Show the largest absolute loss and distinguish step rate from overall rate.

Analisis funnel tujuh hari. Dari 120 pengunjung unik, 72 memulai checkout dan 36 membayar. Tunjukkan kehilangan terbesar dan bedakan persentase tiap tahap dari total.

~~~sh
vea plan --recipe analytics
~~~

**Example output**

48 visitors left before checkout and 36 left during it. Half of checkout starters paid. Overall conversion was 30%.

**Check**

Confirm the cohort and event order. Reconcile 48 + 36 + 36 = 120. Do not infer the cause of the losses.

[Inspect this plan](https://vea.manef.dev/#planner/analytics)

## Teach conversion rates

Design a 20-minute lesson on choosing the right denominator. Use 36 purchases from 120 visits, then assess learners with a new example of 8 purchases from 40 visits.

Buat pelajaran 20 menit tentang cara memilih penyebut. Gunakan 36 pembelian dari 120 kunjungan. Uji dengan 8 pembelian dari 40 kunjungan.

~~~sh
vea plan --recipe lesson
~~~

**Example output**

Model 36 / 120 = 30%. Use 2 minutes for a diagnostic, 5 for a demonstration, 6 for guided practice, 5 for independent work and 2 for feedback.

**Check**

The lesson totals 20 minutes. The separate answer key awards one point for choosing 40 and one for finding 20%.

[Inspect this plan](https://vea.manef.dev/#planner/lesson)

## Synthesize interview notes

Turn these fictional notes into a product requirement. A reported a missing download twice. B found it in email. C expected it in the app. Preserve counterexamples.

Rangkum catatan fiktif menjadi kebutuhan produk. A dua kali kesulitan menemukan unduhan, B menemukannya di email, C mengharapkannya di aplikasi. Sertakan bukti yang bertentangan.

~~~sh
vea plan --recipe interviews
~~~

**Example output**

A and C suggest a discoverability problem. B shows that email can work. Test an in-app link alongside email before replacing the existing channel.

**Check**

Count A only once. Keep the three observation IDs. Avoid population estimates from this sample.

[Inspect this plan](https://vea.manef.dev/#planner/interviews)

## Answer a delayed export ticket

Draft an unsent reply and a shift handoff for a customer whose export has been queued for ten minutes. The cause and completion time are unknown.

Tulis draf balasan dan serah terima tiket ekspor yang sudah antre sepuluh menit. Penyebab dan waktu selesai belum diketahui. Jangan kirim pesan.

~~~sh
vea plan --recipe support
~~~

**Example output**

Your export is still queued. Please share the job reference so we can look it up without starting another export. We do not have a confirmed completion time yet.

**Check**

Keep internal escalation steps separate. Ask for no credentials, promise no deadline and leave the draft unsent.

[Inspect this plan](https://vea.manef.dev/#planner/support)

## Scope a sponsor proposal

Draft an offer for two product demos with one review round each. Paid distribution is excluded. Leave price and delivery dates open until approved.

Buat draf penawaran dua demo produk dengan satu putaran revisi per demo. Distribusi berbayar di luar cakupan. Biarkan harga dan jadwal menunggu persetujuan.

~~~sh
vea plan --recipe proposal
~~~

**Example output**

Two demo files, each matched to an approved script and one review round. The sponsor supplies brand assets. Paid media is outside scope.

**Check**

Verify two outputs and two review rounds in total. Keep unapproved amounts and dates out of the offer.

[Inspect this plan](https://vea.manef.dev/#planner/proposal)

## Hand over a shift

Prepare a repeatable handoff for a queued job at 14.00 WIB. Support owns the 14.30 check. Escalate if it is still queued and avoid duplicate jobs.

Buat SOP serah terima pekerjaan yang antre pukul 14.00 WIB. Tim dukungan memeriksa pukul 14.30. Eskalasi jika masih antre dan hindari duplikasi.

~~~sh
vea plan --recipe operations
~~~

**Example output**

At 14.30 WIB, support looks up the existing job ID. If queued, attach the current status and escalate. If complete, verify the file before closing.

**Check**

Test queued, completed and unknown-ID branches. Keep a single owner and ensure no branch submits a duplicate.

[Inspect this plan](https://vea.manef.dev/#planner/operations)

## Translate checkout controls

Localize “Save {count} items” and “Publish now” for an Indonesian interface. Keep placeholders intact and distinguish private saving from publication.

Terjemahkan “Save {count} items” dan “Publish now” ke bahasa Indonesia. Pertahankan variabel dan bedakan simpan privat dari publikasi.

~~~sh
vea plan --recipe localize
~~~

**Example output**

Save {count} items → Simpan {count} item. Publish now → Terbitkan sekarang.

**Check**

Compare placeholders for each key. Render counts 0, 1 and 1000. Confirm the publishing control still signals an immediate public action.

[Inspect this plan](https://vea.manef.dev/#planner/localize)
