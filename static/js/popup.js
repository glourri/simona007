/* =====================================================================
   🆕 popup.js — POP-UP TENGAH UNTUK SEMUA HALAMAN (guru & admin)
   Isi:
     A. tampilkanPesan(teks, jenis)  -> pesan hasil: berhasil / gagal / info
     B. konfirmasi(teks)             -> tanya dulu sebelum aksi (Ya / Batal)
     C. Otomatis: baca pesan Django dari #data-pesan saat halaman dibuka
     D. Otomatis: ganti semua confirm('...') bawaan browser jadi pop-up ini
   ===================================================================== */
(function () {

    // ---------- Pengaturan tampilan tiap jenis pop-up ----------
    const IKON  = { success: 'bi-check-lg', error: 'bi-x-lg', warning: 'bi-exclamation-lg', info: 'bi-info-lg', tanya: 'bi-question-lg' };
    const JUDUL = { success: 'Berhasil!', error: 'Gagal', warning: 'Perhatian', info: 'Informasi', tanya: 'Apakah Anda yakin?' };
    const LAMA_TAMPIL = 1500;      // pesan berhasil/info hilang sendiri setelah 2,5 detik

    let antrean = [];              // pesan yang menunggu giliran (kalau ada beberapa pesan sekaligus)
    let sedangTampil = false;

    // ---------- Fungsi dasar: buat & tampilkan kotak pop-up ----------
    function bukaPopup(opsi) {
        const lapisan = document.createElement('div');          // latar gelap satu layar
        lapisan.className = 'popup-lapisan';

        const kotak = document.createElement('div');            // kotak putih di tengah
        kotak.className = 'popup-kotak';
        kotak.setAttribute('role', 'dialog');
        kotak.setAttribute('aria-modal', 'true');

        // Ikon bulat besar
        const ikon = document.createElement('div');
        ikon.className = 'popup-ikon ' + opsi.jenis;
        ikon.innerHTML = '<i class="bi ' + (IKON[opsi.jenis] || IKON.info) + '"></i>';

        // Judul + isi pesan (textContent = aman, teks tidak dibaca sebagai kode HTML)
        // ✏️ DIUBAH (Lulu): pesan BERHASIL/INFO cukup satu kalimat utama yang besar (tanpa catatan kecil).
        //    Pesan GAGAL/PERHATIAN/KONFIRMASI tetap ada penjelasan kecil, karena dibutuhkan untuk memperbaiki.
        const ringkas = !opsi.judul && (opsi.jenis === 'success' || opsi.jenis === 'info');
        const judul = document.createElement('h3');
        judul.textContent = ringkas ? opsi.teks : (opsi.judul || JUDUL[opsi.jenis] || JUDUL.info);
        kotak.append(ikon, judul);
        if (!ringkas) {
            const isi = document.createElement('p');
            isi.textContent = opsi.teks;
            kotak.appendChild(isi);
        }

        // Baris tombol
        if (opsi.tombol && opsi.tombol.length) {
            const barisTombol = document.createElement('div');
            barisTombol.className = 'popup-tombol';
            opsi.tombol.forEach(function (t) {
                const b = document.createElement('button');
                b.type = 'button';
                b.className = t.kelas;
                b.textContent = t.teks;
                b.addEventListener('click', t.aksi);
                barisTombol.appendChild(b);
            });
            kotak.appendChild(barisTombol);
        }

        // Garis waktu tipis di bawah (hanya untuk pesan yang hilang sendiri)
        if (opsi.otomatisTutup) {
            const garis = document.createElement('div');
            garis.className = 'popup-waktu';
            garis.style.animationDuration = LAMA_TAMPIL + 'ms';
            kotak.appendChild(garis);
        }

        lapisan.appendChild(kotak);
        document.body.appendChild(lapisan);
        requestAnimationFrame(function () { lapisan.classList.add('tampil'); });   // jalankan animasi muncul

        // Fokus ke tombol pertama supaya bisa langsung tekan Enter
        const tombolPertama = kotak.querySelector('button');
        if (tombolPertama) tombolPertama.focus();

        function tutup() {
            lapisan.classList.remove('tampil');                 // animasi menghilang
            document.removeEventListener('keydown', tekanTombol);
            setTimeout(function () { lapisan.remove(); }, 200);
        }
        function tekanTombol(e) {
            if (e.key === 'Escape' && opsi.saatEsc) opsi.saatEsc();
        }
        document.addEventListener('keydown', tekanTombol);

        // Klik area gelap di luar kotak
        lapisan.addEventListener('click', function (e) {
            if (e.target === lapisan && opsi.saatKlikLuar) opsi.saatKlikLuar();
        });

        return { tutup: tutup };
    }

    // ---------- A. PESAN HASIL (berhasil / gagal / info) ----------
    function tampilkanPesan(teks, jenis) {
        jenis = (jenis || 'info').split(' ')[0];               // tag Django bisa "success extra" -> ambil kata pertama
        if (!IKON[jenis]) jenis = 'info';
        antrean.push({ teks: teks, jenis: jenis });
        prosesAntrean();
    }

    function prosesAntrean() {
        if (sedangTampil || antrean.length === 0) return;
        sedangTampil = true;
        const pesan = antrean.shift();

        // Berhasil & info -> hilang sendiri. Gagal & perhatian -> harus klik tombol
        // ✏️ DIUBAH (Lulu): pesan yang menyebut password (akun baru / reset) TIDAK hilang sendiri,
        //    supaya admin sempat mencatat password awalnya. Harus klik "Oke".
        const adaPassword = /password/i.test(pesan.teks);
        const otomatis = (pesan.jenis === 'success' || pesan.jenis === 'info') && !adaPassword;
        let popup;
        function selesai() {
            if (!popup) return;
            popup.tutup();
            popup = null;
            setTimeout(function () { sedangTampil = false; prosesAntrean(); }, 220);   // lanjut pesan berikutnya
        }

        popup = bukaPopup({
            jenis: pesan.jenis,
            teks: pesan.teks,
            otomatisTutup: otomatis,
            tombol: otomatis ? [] : [{ teks: 'Oke, mengerti', kelas: 'popup-btn-utama', aksi: selesai }],
            saatEsc: selesai,
            saatKlikLuar: otomatis ? selesai : null,             // pesan gagal tidak tertutup kalau klik di luar
        });
        if (otomatis) setTimeout(selesai, LAMA_TAMPIL);
    }

    // ---------- B. KONFIRMASI (Ya / Batal) -> hasilnya true atau false ----------
    function konfirmasi(teks) {
        // Pesan berisi kata "hapus" / "nonaktif" dianggap berbahaya -> tombol Ya berwarna merah
        const bahaya = /hapus|nonaktif|keluar/i.test(teks);
        return new Promise(function (jawab) {
            let popup;
            function pilih(hasil) { popup.tutup(); jawab(hasil); }
            popup = bukaPopup({
                jenis: 'tanya',
                teks: teks,
                tombol: [
                    { teks: 'Batal', kelas: 'popup-btn-kedua', aksi: function () { pilih(false); } },
                    { teks: 'Ya, lanjutkan', kelas: bahaya ? 'popup-btn-bahaya' : 'popup-btn-utama', aksi: function () { pilih(true); } },
                ],
                saatEsc: function () { pilih(false); },
                saatKlikLuar: function () { pilih(false); },
            });
        });
    }

    // ---------- D1. Form bertanda data-konfirmasi="..." -> tanya dulu sebelum dikirim ----------
    document.addEventListener('submit', function (e) {
        const form = e.target;
        const teks = form.dataset.konfirmasi;
        if (!teks || form.dataset.sudahYakin === '1') return;   // tidak perlu tanya / sudah dijawab "Ya"
        e.preventDefault();                                     // tahan dulu pengirimannya
        const tombolPengirim = e.submitter;
        konfirmasi(teks).then(function (ya) {
            if (!ya) return;
            form.dataset.sudahYakin = '1';
            if (form.requestSubmit) form.requestSubmit(tombolPengirim || undefined);
            else form.submit();
            setTimeout(function () { delete form.dataset.sudahYakin; }, 0);
        });
    }, true);

    // ---------- Saat halaman selesai dimuat ----------
    document.addEventListener('DOMContentLoaded', function () {

        // D2. Ubah otomatis onsubmit="return confirm('...')" lama -> data-konfirmasi
        const polaConfirm = /confirm\(\s*(['"])([\s\S]*?)\1\s*\)/;
        document.querySelectorAll('form[onsubmit]').forEach(function (form) {
            const cocok = (form.getAttribute('onsubmit') || '').match(polaConfirm);
            if (cocok) {
                form.dataset.konfirmasi = cocok[2];
                form.removeAttribute('onsubmit');
            }
        });

        // D3. Tombol/link dengan onclick="return confirm('...')" -> pakai pop-up juga
        document.querySelectorAll('[onclick]').forEach(function (el) {
            const cocok = (el.getAttribute('onclick') || '').match(polaConfirm);
            if (!cocok) return;
            const teks = cocok[2];
            el.removeAttribute('onclick');
            el.addEventListener('click', function (e) {
                e.preventDefault();
                konfirmasi(teks).then(function (ya) {
                    if (!ya) return;
                    const form = el.form || el.closest('form');
                    if (form) {
                        form.dataset.sudahYakin = '1';
                        if (form.requestSubmit) form.requestSubmit(el.type === 'submit' ? el : undefined);
                        else form.submit();
                    } else if (el.href) {
                        window.location.href = el.href;
                    }
                });
            });
        });

        // C. Tampilkan pesan dari Django (ditulis di #data-pesan oleh base_guru / base_admin)
        document.querySelectorAll('#data-pesan [data-jenis]').forEach(function (d) {
            tampilkanPesan(d.textContent.trim(), d.dataset.jenis);
        });
    });

    // Bisa dipanggil dari halaman mana saja
    window.tampilkanPesan = tampilkanPesan;
    window.konfirmasi = konfirmasi;
    window.tampilkanToast = tampilkanPesan;   // nama lama (dipakai tombol "segera hadir" Kajol) tetap jalan
})();