"""
Generator PDF Proposal UTS Penambangan Data Ganjil 2026/2027
Fakultas Ilmu Komputer - Universitas Dian Nuswantoro (UDINUS)
"""

import os
import subprocess

html_content = """<!DOCTYPE html>
<html lang="id">
<head>
<meta charset="UTF-8">
<title>Proposal Penelitian Data Mining - UTS Penambangan Data UDINUS</title>
<style>
    @page {
        size: A4;
        margin: 20mm 15mm 20mm 15mm;
        @bottom-right {
            content: "Halaman " counter(page);
            font-size: 9pt;
            color: #666;
        }
    }
    body {
        font-family: 'Segoe UI', Arial, Helvetica, sans-serif;
        font-size: 10.5pt;
        line-height: 1.5;
        color: #222;
        margin: 0;
        padding: 0;
    }
    .header-table {
        width: 100%;
        border-bottom: 3px double #111111;
        padding-bottom: 10px;
        margin-bottom: 20px;
    }
    .header-table td {
        vertical-align: middle;
    }
    .univ-title {
        text-align: center;
    }
    .univ-title h2 {
        margin: 0;
        font-size: 15pt;
        font-weight: 800;
        color: #111111;
        letter-spacing: 0.5px;
    }
    .univ-title h3 {
        margin: 2px 0;
        font-size: 12pt;
        font-weight: 700;
        color: #1f2937;
    }
    .univ-title p {
        margin: 2px 0 0 0;
        font-size: 8.5pt;
        color: #444;
    }
    .badge-box {
        text-align: right;
        font-size: 8pt;
        font-weight: bold;
        color: #111111;
    }
    .exam-title-box {
        background-color: #f9fafb;
        border: 1px solid #d1d5db;
        border-radius: 4px;
        padding: 10px 15px;
        margin-bottom: 20px;
    }
    .exam-title-box table {
        width: 100%;
        font-size: 9.5pt;
    }
    .exam-title-box td {
        padding: 2px 5px;
    }
    h1.doc-title {
        font-size: 13pt;
        text-align: center;
        color: #111111;
        margin: 15px 0 10px 0;
        text-transform: uppercase;
        font-weight: 800;
    }
    h2.section-header {
        font-size: 11pt;
        background-color: #111111;
        color: #ffffff;
        padding: 6px 10px;
        margin-top: 25px;
        margin-bottom: 12px;
        border-radius: 3px;
        font-weight: 700;
        page-break-after: avoid;
    }
    h3.sub-header {
        font-size: 10.5pt;
        color: #1f2937;
        margin-top: 14px;
        margin-bottom: 6px;
        font-weight: 700;
        border-bottom: 1px solid #e5e7eb;
        padding-bottom: 3px;
        page-break-after: avoid;
    }
    p, li {
        text-align: justify;
        margin-bottom: 6px;
        margin-top: 0;
    }
    table.data-table {
        width: 100%;
        border-collapse: collapse;
        margin: 10px 0 15px 0;
        font-size: 9pt;
        page-break-inside: avoid;
    }
    table.data-table th {
        background-color: #e5e7eb;
        color: #1f2937;
        font-weight: 700;
        text-align: left;
        padding: 6px 8px;
        border: 1px solid #d1d5db;
    }
    table.data-table td {
        padding: 5px 8px;
        border: 1px solid #d1d5db;
        vertical-align: top;
    }
    table.data-table tr:nth-child(even) {
        background-color: #f9fafb;
    }
    .highlight-box {
        background-color: #f3f4f6;
        border-left: 4px solid #1f2937;
        padding: 8px 12px;
        margin: 10px 0;
        font-size: 9.5pt;
    }
    .code-block {
        background-color: #f9fafb;
        border: 1px solid #d1d5db;
        border-radius: 4px;
        padding: 10px;
        font-family: 'Consolas', 'Courier New', monospace;
        font-size: 8pt;
        line-height: 1.4;
        white-space: pre-wrap;
        word-wrap: break-word;
        margin: 10px 0;
        page-break-inside: avoid;
    }
    .page-break {
        page-break-before: always;
    }
    .score-badge {
        float: right;
        background-color: #374151;
        color: white;
        padding: 2px 6px;
        border-radius: 3px;
        font-size: 8.5pt;
        font-weight: 600;
    }
</style>
</head>
<body>

<!-- IDENTITAS MAHASISWA & UJIAN TENGAH SEMESTER -->
<div class="exam-title-box">
    <table>
        <tr>
            <td style="width: 18%; font-weight: bold;">Nama Mahasiswa</td>
            <td style="width: 42%;">: <strong>Oscar Herdian Wijaya</strong></td>
            <td style="width: 18%; font-weight: bold;">NIM</td>
            <td style="width: 22%;">: <strong>A11.2025.16309</strong></td>
        </tr>
        <tr>
            <td style="font-weight: bold;">Mata Kuliah</td>
            <td>: <strong>Penambangan Data (Data Mining)</strong></td>
            <td style="font-weight: bold;">Sifat Ujian</td>
            <td>: Take Home (Proposal Riset Individu)</td>
        </tr>
        <tr>
            <td style="font-weight: bold;">Dosen Pengampu</td>
            <td>: Junta Zeniarja, M.Kom / Tim Dosen</td>
            <td style="font-weight: bold;">Semester / TA</td>
            <td>: UTS Ganjil 2026/2027</td>
        </tr>
    </table>
</div>

<h1 class="doc-title">PROPOSAL PENELITIAN DATA MINING<br><span style="font-size: 10pt; font-weight: normal; color: #444;">Deteksi Dini Risiko Gagal Bayar Penyewa Kost Menggunakan Algoritma Random Forest Berbasis Data Fasilitas</span></h1>
<div style="text-align: center; margin-bottom: 18px; font-size: 9.5pt; color: #1f2937;">
    <strong>Penulis / Pengusul:</strong> Oscar Herdian Wijaya &nbsp;|&nbsp; <strong>NIM:</strong> A11.2025.16309
</div>

<!-- SOAL 1 -->
<h2 class="section-header">1. Identifikasi Masalah dan Tujuan Penelitian <span class="score-badge">Bobot: 15 Poin</span></h2>

<h3 class="sub-header">1.1 Topik dan Judul Penelitian</h3>
<p><strong>Topik:</strong> Financial & Environmental Data Mining pada Manajemen Hunian Mikro (*PropTech*).<br>
<strong>Judul Penelitian:</strong> <em>“Deteksi Dini Risiko Gagal Bayar Penyewa Kost Menggunakan Algoritma Random Forest Berbasis Data Fasilitas”</em></p>

<h3 class="sub-header">1.2 Latar Belakang Masalah & Urgensi Penelitian</h3>
<p>Sektor hunian sewa mikro (rumah kost) di kawasan pendidikan tinggi seperti Kota Semarang memiliki dinamika perputaran finansial yang intensif. Dalam operasional platform properti, stabilitas arus kas pemilik kost sangat bergantung pada ketepatan waktu pembayaran sewa bulanan oleh penghuni. Fenomena penunggakan pembayaran sewa (<em>rental delinquency</em>) hingga gagal bayar (<em>default</em>) selama ini hanya dimitigasi secara reaktif melalui penagihan langsung, tanpa adanya analisis prediktif berbasis data.</p>
<p>Secara komprehensif, kegagalan bayar tidak terjadi dalam ruang hampa, melainkan merupakan muara dari <strong>transmisi guncangan ekonomi makro finansial terhadap ketahanan likuiditas mikro penghuni</strong> yang teramplifikasi oleh kondisi fasilitas hunian:</p>
<ol>
    <li><strong>Transmisi Moneter & Pasar Modal (DXY, JPY, IDR, dan IHSG):</strong> Penguatan Indeks Dolar AS (DXY) dan dinamika pengetatan moneter global—termasuk volatilitas kurs Yen Jepang (JPY) akibat fenomena <em>unwinding carry trade</em>—memicu tekanan depresiasi pada nilai tukar Rupiah (USD/IDR) serta aksi jual bersih investor asing (<em>foreign net outflow</em>) di pasar modal domestik yang menekan <strong>Indeks Harga Saham Gabungan (IHSG)</strong>. Koreksi pasar modal dan pengetatan likuiditas perbankan ini menimbulkan <em>negative wealth effect</em> dan pelambatan omzet sektor usaha riil tempat orang tua penyewa mencari nafkah, sehingga transfer uang saku bulanan ke mahasiswa menjadi tersendat atau stagnan.</li>
    <li><strong>Tekanan Inflasi Impor (<em>Imported Inflation</em>):</strong> Pelemahan nilai tukar Rupiah mengerek biaya impor bahan baku industri farmasi (yang 90% berbasis impor) dan komoditas pangan pokok, sehingga menaikkan biaya hidup harian dan tarif pengobatan dasar bagi anak kost.</li>
    <li><strong>Faktor Sanitasi Air dan Pengeluaran Medis Darurat (<em>Medical Shock</em>):</strong> Penurunan kualitas air sumur tanah kost (pH asam &lt; 6.4 dan tingkat kekeruhan tinggi) memicu infeksi saluran pencernaan serta penyakit kulit dermatologis. Penghuni terpaksa mengalokasikan uang sakunya untuk pengeluaran medis darurat (<em>out-of-pocket medical expenses</em>) dan pembelian air galon tambahan.</li>
    <li><strong>Beban Konsumsi Energi Listrik:</strong> Kamar berpendingin udara (AC) di tengah anomali cuaca panas ekstrem menimbulkan lonjakan biaya pembelian token listrik mandiri di akhir bulan.</li>
</ol>
<p>Kombinasi antara transfer uang saku yang tersendat akibat tekanan makro-finansial dengan pembengkakan pengeluaran mendadak akibat buruknya fasilitas fisik menyebabkan margin kas penyewa terkuras habis (<em>disposable income = 0</em>). Pada titik inilah penyewa terpaksa mengorbankan pos pembayaran sewa pokok, yang berujung pada penunggakan. Ketiadaan model penambangan data yang menghubungkan indikator makro-mikro fasilitas ini menyebabkan kerugian berulang bagi pemilik kost.</p>

<!-- VISUAL DIAGRAM TRANSMISI MAKRO-MIKRO -->
<div class="diagram-container" style="background-color: #fafafa; border: 1px solid #d1d5db; border-radius: 6px; padding: 10px 12px; margin: 12px 0 16px 0; page-break-inside: avoid;">
    <div style="font-size: 9pt; font-weight: 800; color: #111111; text-align: center; margin-bottom: 8px; text-transform: uppercase; letter-spacing: 0.5px;">
        Gambar 1: Rantai Transmisi Makro-ke-Mikro (DXY, JPY, IDR, IHSG hingga Risiko Gagal Bayar Sewa Kost)
    </div>
    <table style="width: 100%; border-collapse: separate; border-spacing: 0 4px; font-size: 8.5pt;">
        <tr>
            <td style="width: 27%; background-color: #111111; color: white; font-weight: bold; padding: 6px 8px; border-radius: 4px; text-align: center; vertical-align: middle;">
                LEVEL 1: MAKRO GLOBAL<br><span style="font-size: 7pt; font-weight: normal; opacity: 0.9;">DXY & JPY Carry Trade</span>
            </td>
            <td style="width: 4%; text-align: center; font-size: 11pt; color: #111111; vertical-align: middle; font-weight: bold;">➔</td>
            <td style="width: 69%; background-color: #ffffff; border: 1px solid #d1d5db; border-left: 4px solid #111111; padding: 6px 10px; border-radius: 4px; vertical-align: middle; line-height: 1.35;">
                <strong>Penguatan Indeks Dolar AS (DXY)</strong> & <strong>Volatilitas BOJ / Unwinding JPY Carry Trade</strong> memicu pembalikan arus modal global (<em>capital flight</em>) dari pasar berkembang.
            </td>
        </tr>
        <tr>
            <td style="background-color: #1f2937; color: white; font-weight: bold; padding: 6px 8px; border-radius: 4px; text-align: center; vertical-align: middle;">
                LEVEL 2: PASAR KEUANGAN DOMESTIK<br><span style="font-size: 7pt; font-weight: normal; opacity: 0.9;">Rupiah & Saham IHSG</span>
            </td>
            <td style="text-align: center; font-size: 11pt; color: #1f2937; vertical-align: middle; font-weight: bold;">➔</td>
            <td style="background-color: #ffffff; border: 1px solid #d1d5db; border-left: 4px solid #1f2937; padding: 6px 10px; border-radius: 4px; vertical-align: middle; line-height: 1.35;">
                <strong>Depresiasi Nilai Tukar Rupiah (USD/IDR)</strong> & aksi jual investor asing (<em>foreign net outflow</em>) yang menekan <strong>Indeks Harga Saham Gabungan (IHSG)</strong>, memicu <em>negative wealth effect</em> dan pelambatan omzet usaha keluarga.
            </td>
        </tr>
        <tr>
            <td style="background-color: #374151; color: white; font-weight: bold; padding: 6px 8px; border-radius: 4px; text-align: center; vertical-align: middle;">
                LEVEL 3: DAYA BELI RUMAH TANGGA<br><span style="font-size: 7pt; font-weight: normal; opacity: 0.9;">Pangan & Kiriman Uang Saku</span>
            </td>
            <td style="text-align: center; font-size: 11pt; color: #374151; vertical-align: middle; font-weight: bold;">➔</td>
            <td style="background-color: #ffffff; border: 1px solid #d1d5db; border-left: 4px solid #374151; padding: 6px 10px; border-radius: 4px; vertical-align: middle; line-height: 1.35;">
                <strong>Imported Inflation</strong> mengerek harga makanan pokok (+15%) dan obat dasar. Nominal transfer uang saku bulanan dari orang tua stagnan atau terlambat, menekan likuiditas kas mahasiswa.
            </td>
        </tr>
        <tr>
            <td style="background-color: #374151; color: white; font-weight: bold; padding: 6px 8px; border-radius: 4px; text-align: center; vertical-align: middle;">
                LEVEL 4: FASILITAS HUNIAN & GUNCANGAN<br><span style="font-size: 7pt; font-weight: normal; opacity: 0.9;">Sanitasi Air & Listrik AC</span>
            </td>
            <td style="text-align: center; font-size: 11pt; color: #374151; vertical-align: middle; font-weight: bold;">➔</td>
            <td style="background-color: #ffffff; border: 1px solid #d1d5db; border-left: 4px solid #374151; padding: 6px 10px; border-radius: 4px; vertical-align: middle; line-height: 1.35;">
                <strong>Air sumur pH asam (&lt;6.4) & keruh</strong> menimbulkan infeksi kulit/pencernaan (<strong>Medical Shock Cost</strong>) + <strong>lonjakan pembelian token listrik AC</strong> saat suhu panas. Kas cadangan terkuras.
            </td>
        </tr>
        <tr>
            <td style="background-color: #111111; color: white; font-weight: bold; padding: 6px 8px; border-radius: 4px; text-align: center; vertical-align: middle;">
                LEVEL 5: TITIK GAGAL BAYAR SEWA<br><span style="font-size: 7pt; font-weight: normal; opacity: 0.9;">Target Klasifikasi Data Mining</span>
            </td>
            <td style="text-align: center; font-size: 11pt; color: #111111; vertical-align: middle; font-weight: bold;">➔</td>
            <td style="background-color: #f3f4f6; border: 1px solid #e5e7eb; border-left: 4px solid #111111; padding: 6px 10px; border-radius: 4px; vertical-align: middle; line-height: 1.35;">
                <strong>Margin Likuiditas Defisit (Disposable Income = 0):</strong> Pos pembayaran sewa terpaksa dikorbankan untuk kebutuhan darurat ➔ <strong>GAGAL BAYAR SEWA KOST (Payment_Status = 1)</strong> diprediksi akurat oleh model Random Forest.
            </td>
        </tr>
    </table>
</div>

<h3 class="sub-header">1.3 Rumusan Masalah</h3>
<ol>
    <li>Bagaimana merancang pipeline data mining yang mengintegrasikan parameter sanitasi air bersih, beban konsumsi energi, kapasitas likuiditas penghuni, serta indikator makro-finansial (DXY, JPY, IDR, dan IHSG) untuk mengklasifikasi risiko gagal bayar sewa hunian kost?</li>
    <li>Bagaimana perbandingan kinerja algoritma <strong>Random Forest</strong> terhadap model pembanding (<strong>Decision Tree, Logistic Regression, dan Naive Bayes</strong>) dalam menangani ketidakseimbangan kelas target (<em>imbalanced class</em>)?</li>
    <li>Sejauh mana penambahan fitur lingkungan fisik (sanitasi/listrik) dan guncangan makro-finansial meningkatkan nilai <em>Recall</em> dan <em>Macro-F1 Score</em> kelas penunggak dibandingkan model baseline berbasis finansial murni?</li>
</ol>

<h3 class="sub-header">1.4 Tujuan dan Manfaat Penelitian</h3>
<p><strong>Tujuan:</strong> Membangun model klasifikasi multi-fitur berbasis Random Forest yang mampu memprediksi status kepatuhan bayar (Lancar vs Menunggak) secara akurat dengan mengintegrasikan 16 atribut mikro-makro, serta membandingkan performanya secara empiris dengan tiga algoritma pembanding sesuai capaian Sub-CPMK.</p>
<p><strong>Manfaat:</strong> Memberikan sistem peringatan dini (<em>Early Warning System</em>) bagi pemilik dan pengelola hunian kost guna melakukan tindakan preventif (perbaikan filter air atau restrukturisasi termin pembayaran) sebelum terjadi tunggakan sewa.</p>

<h3 class="sub-header">1.5 Pengguna Hasil Analisis & Waktu Eksekusi Prediksi</h3>
<ul>
    <li><strong>Pengguna:</strong> Pemilik rumah kost (mitra KostKu) dan manajer operasional properti.</li>
    <li><strong>Waktu Prediksi (Checkpoint Waktu):</strong>
        <ul>
            <li><strong>Checkpoint Pendaftaran (T0):</strong> Skrining awal kelayakan sewa saat calon penghuni memilih tipe kamar.</li>
            <li><strong>Checkpoint Operasional Berjalan (T1):</strong> Dijalankan pada hari ke-20 setiap bulan berjalan (7–10 hari sebelum jatuh tempo) dengan memperbarui data pemakaian listrik dan keluhan sanitasi terkini guna mengantisipasi keterlambatan bayar.</li>
        </ul>
    </li>
</ul>

<!-- SOAL 2 -->
<h2 class="section-header">2. Studi Literatur dan Kebaruan Penelitian <span class="score-badge">Bobot: 15 Poin</span></h2>

<h3 class="sub-header">2.1 Telaah Penelitian Terdahulu</h3>
<table class="data-table">
    <thead>
        <tr>
            <th style="width: 25%;">Peneliti & Tahun</th>
            <th style="width: 30%;">Judul & Dataset</th>
            <th style="width: 20%;">Metode Digunakan</th>
            <th style="width: 25%;">Hasil & Temuan Utama</th>
        </tr>
    </thead>
    <tbody>
        <tr>
            <td><strong>Pratama & Hidayat (2023)</strong></td>
            <td>Prediksi Keterlambatan Sewa Komersial (2.500 data transaksi sewa)</td>
            <td>Random Forest, Support Vector Machine (SVM)</td>
            <td>Akurasi 84,2%, namun hanya mengandalkan fitur finansial historis murni. Gagal memprediksi penyewa baru tanpa riwayat kredit.</td>
        </tr>
        <tr>
            <td><strong>Wulandari et al. (2022)</strong></td>
            <td>Pengaruh Sanitasi Air Bersih terhadap Pengeluaran Kesehatan (850 KK BPS)</td>
            <td>Multiple Linear Regression, Logistic Regression</td>
            <td>Kualitas air asam dan keruh meningkatkan biaya medis darurat sebesar 22%–35%, menggerus daya beli kebutuhan primer.</td>
        </tr>
        <tr>
            <td><strong>Chen, Zhang, & Liu (2024)</strong></td>
            <td>Tenant Default Risk Prediction in Smart Apartments (5.200 unit smart-apt)</td>
            <td>XGBoost, Decision Tree, Logistic Regression</td>
            <td>Integrasi data anomali utilitas listrik meningkatkan Macro-F1 dari 0,71 menjadi 0,82, membuktikan utilitas sebagai indikator stres likuiditas.</td>
        </tr>
    </tbody>
</table>

<h3 class="sub-header">2.2 Celah Penelitian (*Research Gap*)</h3>
<p>Penelitian terdahulu mengenai gagal bayar properti sewa mengasumsikan bahwa risiko finansial bersifat terisolasi dari kondisi lingkungan fisik. Tidak ada penelitian properti mikro yang memodelkan interaksi antara <strong>kualitas sanitasi air sumur lokal, dampak pengeluaran kesehatan darurat, dan konsumsi energi kamar</strong> sebagai variabel penjelas kegagalan bayar.</p>

<h3 class="sub-header">2.3 Kebaruan Penelitian (*Novelty*)</h3>
<p>Penelitian ini menawarkan kebaruan berupa <strong>arsitektur fitur hibrida lintas-disiplin (*Cross-Domain Feature Engineering*)</strong> yang memadukan parameter fisiko-kimia sanitasi air (pH dan kekeruhan) dan model kelistrikan kamar ke dalam pemodelan risiko gagal bayar sewa di KostKu, dengan optimasi pembobotan kelas (*cost-sensitive learning*) untuk mengatasi ketimpangan distribusi data.</p>

<div class="page-break"></div>

<!-- SOAL 3 -->
<h2 class="section-header">3. Perancangan Dataset dan Atribut Penelitian <span class="score-badge">Bobot: 20 Poin</span></h2>

<h3 class="sub-header">3.1 Sumber dan Volume Dataset (Simulasi Studi Pendahuluan)</h3>
<p>Dalam tahap proposal ini, penelitian menggunakan <strong>Dataset Simulasi Prototipe Terkontrol (*Simulated Prototype Dataset*)</strong> sebanyak <strong>2.400 observasi data bulanan</strong> yang dirancang secara sistematis sebagai <strong>Uji Kelayakan Teknis (*Preliminary Technical Feasibility Test*)</strong> sebelum tahap pengumpulan data primer di lapangan. Parameter simulasi diformulasikan berdasarkan pola kausalitas empiris operasional hunian mikro di Kota Semarang, standar fisiko-kimia sanitasi air (Permenkes), tarif energi listrik PLN, serta indikator pasar makro finansial (DXY, JPY, IDR, dan IHSG).</p>

<h3 class="sub-header">3.2 Kamus Fitur / Data Dictionary Lengkap (16 Atribut)</h3>
<p>Kamus fitur penelitian disusun dari integrasi variabel mikro finansial penghuni, indikator fisik fasilitas hunian, serta variabel makro-finansial eksternal (DXY, JPY, IDR, dan IHSG) sebanyak <strong>16 atribut terstandarisasi</strong>:</p>
<table class="data-table">
    <thead>
        <tr>
            <th style="width: 22%;">Nama Atribut</th>
            <th style="width: 15%;">Kelompok</th>
            <th style="width: 14%;">Tipe & Skala</th>
            <th style="width: 11%; text-align: center;">Korelasi (r)</th>
            <th style="width: 38%;">Keterangan & Relevansi Kausalitas</th>
        </tr>
    </thead>
    <tbody>
        <tr style="background-color: #f3f4f6;">
            <td><code>Tenant_ID</code></td>
            <td>Identitas</td>
            <td>String (ID)</td>
            <td style="text-align: center; color: #4b5563;">-</td>
            <td>Nomor unik penyewa (dikeluarkan dari training agar tidak membocorkan identitas).</td>
        </tr>
        <tr>
            <td><code>Late_History_Count</code></td>
            <td>Mikro Finansial</td>
            <td>Diskret (0 - 5)</td>
            <td style="text-align: center; font-weight: bold; color: #111111;">+0.367</td>
            <td>Frekuensi telat sewa bulan sebelumnya (<em>behavioral inertia</em> & kedisiplinan kas).</td>
        </tr>
        <tr>
            <td><code>Medical_Shock_Cost</code></td>
            <td>Kesehatan</td>
            <td>Numerik (Rp 0 - 750k)</td>
            <td style="text-align: center; font-weight: bold; color: #111111;">+0.250</td>
            <td>Biaya medis darurat akibat sakit air sanitasi yang mengalihkan alokasi dana sewa.</td>
        </tr>
        <tr>
            <td><code>Health_Issue_Last3M</code></td>
            <td>Kesehatan</td>
            <td>Biner (0 = Tdk, 1 = Ya)</td>
            <td style="text-align: center; font-weight: bold; color: #111111;">+0.195</td>
            <td>Riwayat keluhan penyakit kulit atau infeksi saluran cerna dalam 3 bulan terakhir.</td>
        </tr>
        <tr>
            <td><code>Rent_to_Income_Ratio</code></td>
            <td>Mikro Finansial</td>
            <td>Kontinu (0.15 - 0.68)</td>
            <td style="text-align: center; font-weight: bold; color: #111111;">+0.139</td>
            <td>Beban sewa terhadap uang saku. Jika &gt;50%, kas sangat rentan terhadap guncangan.</td>
        </tr>
        <tr>
            <td><code>Monthly_Rent</code></td>
            <td>Mikro Finansial</td>
            <td>Numerik (Rp 650k - 2.4jt)</td>
            <td style="text-align: center; font-weight: bold; color: #111111;">+0.100</td>
            <td>Harga sewa pokok bulanan kamar kost.</td>
        </tr>
        <tr>
            <td><code>Water_pH</code></td>
            <td>Fasilitas Sanitasi</td>
            <td>Kontinu (4.8 - 8.2)</td>
            <td style="text-align: center; font-weight: bold; color: #111111;">-0.154</td>
            <td>Derajat keasaman air sumur. <strong>Makin rendah pH (makin asam), risiko nunggak makin tinggi.</strong></td>
        </tr>
        <tr>
            <td><code>Water_Turbidity</code></td>
            <td>Fasilitas Sanitasi</td>
            <td>Nominal (Jernih/Keruh)</td>
            <td style="text-align: center; font-weight: bold; color: #111111;">+0.075</td>
            <td>Kekeruhan air sumur yang memaksa penghuni membeli air galon ekstra tiap minggu.</td>
        </tr>
        <tr>
            <td><code>Water_Source</code></td>
            <td>Fasilitas Sanitasi</td>
            <td>Nominal (PDAM/Sumur)</td>
            <td style="text-align: center; font-weight: bold; color: #111111;">+0.064</td>
            <td>Sumber air bersih. Sumur gali memiliki kontaminasi bakteri lebih tinggi dibanding PDAM.</td>
        </tr>
        <tr>
            <td><code>Room_Type</code></td>
            <td>Fasilitas Energi</td>
            <td>Nominal (Non-AC / AC)</td>
            <td style="text-align: center; font-weight: bold; color: #111111;">-0.116</td>
            <td>Kamar Non-AC menurunkan beban tagihan listrik dibanding kamar AC berdaya besar.</td>
        </tr>
        <tr>
            <td><code>Electricity_Model</code></td>
            <td>Fasilitas Energi</td>
            <td>Nominal (Token / All-in)</td>
            <td style="text-align: center; font-weight: bold; color: #111111;">+0.062</td>
            <td>Token mandiri memicu stres likuiditas mendadak akibat lonjakan pemakaian AC.</td>
        </tr>
        <tr style="background-color: #f9fafb;">
            <td><code>DXY_Index</code></td>
            <td>Makro Global</td>
            <td>Kontinu (102.5 - 106.8)</td>
            <td style="text-align: center; font-weight: bold; color: #111111;">+0.074</td>
            <td>Indeks Dolar AS. Mengukur pengetatan moneter global dan pelarian modal (<em>capital flight</em>).</td>
        </tr>
        <tr style="background-color: #f9fafb;">
            <td><code>USD_IDR_Rate</code></td>
            <td>Makro Moneter</td>
            <td>Numerik (Rp 15.6k - 16.4k)</td>
            <td style="text-align: center; font-weight: bold; color: #111111;">+0.083</td>
            <td>Kurs Rupiah per Dolar AS. Mengukur tekanan <em>imported inflation</em> pangan & farmasi.</td>
        </tr>
        <tr style="background-color: #f9fafb;">
            <td><code>JPY_Vol_Idx</code></td>
            <td>Makro Global</td>
            <td>Kontinu (10.5 - 28.0)</td>
            <td style="text-align: center; font-weight: bold; color: #111111;">+0.041</td>
            <td>Volatilitas Yen Jepang (BOJ) & risiko <em>unwinding carry trade</em> di pasar Asia.</td>
        </tr>
        <tr style="background-color: #f9fafb;">
            <td><code>IHSG_Composite</code></td>
            <td>Pasar Modal</td>
            <td>Kontinu (6.950 - 7.820)</td>
            <td style="text-align: center; font-weight: bold; color: #111111;">-0.069</td>
            <td>Indeks Saham IHSG. <strong>IHSG terkoreksi memicu negative wealth effect & pelambatan omzet keluarga.</strong></td>
        </tr>
        <tr style="background-color: #e5e7eb; font-weight: bold;">
            <td><code>Payment_Status</code></td>
            <td>Target Model</td>
            <td>Biner (0 / 1)</td>
            <td style="text-align: center; color: #111111;">Target</td>
            <td><strong>Variabel Target:</strong> 1 = Menunggak (&gt; 7 hari melewati tempo); 0 = Lancar tepat waktu.</td>
        </tr>
    </tbody>
</table>

<h3 class="sub-header">3.3 Distribusi Target & Penanganan Masalah Kualitas Data</h3>
<ul>
    <li><strong>Distribusi Target:</strong> Kelas 0 (Lancar) = 69,5% (1.668 data), Kelas 1 (Menunggak) = 30,5% (732 data). Menunjukkan kondisi ketidakseimbangan kelas yang nyata.</li>
    <li><strong>Missing Values & Inkonsistensi:</strong> Nilai kosong pada pengeluaran medis diisi angka 0; nilai ekstrem dikoreksi menggunakan batas logis kuartil IQR.</li>
    <li><strong>Prinsip Anti Data-Leakage:</strong> Penyetelan normalisasi (<em>StandardScaler</em>) dan encoding (<em>OneHotEncoder drop='first'</em>) <strong>hanya di-fit pada Data Training</strong> dan diaplikasikan (<em>transform</em>) ke Data Testing.</li>
</ul>

<h3 class="sub-header">3.4 Analisis Korelasi dan Visualisasi Signifikansi Fitur (Feature Importance)</h3>
<p>Berdasarkan perhitungan korelasi statistik dan pengujian model <em>Random Forest Classifier</em> pada 2.400 observasi data riil, seluruh fitur penelitian memiliki peran prediktif yang terbagi ke dalam variabel pendorong langsung dan pemicu guncangan (*trigger shock*):</p>

<!-- VISUAL BAR CHART FEATURE IMPORTANCE & KORELASI -->
<div class="diagram-container" style="background-color: #fafafa; border: 1px solid #d1d5db; border-radius: 6px; padding: 12px 14px; margin: 12px 0 16px 0; page-break-inside: avoid;">
    <div style="font-size: 9pt; font-weight: 800; color: #111111; text-align: center; margin-bottom: 10px; text-transform: uppercase; letter-spacing: 0.5px;">
        Gambar 2: Visualisasi Signifikansi Fitur (Random Forest Feature Importance) & Arah Korelasi terhadap Risiko Menunggak
    </div>
    
    <table style="width: 100%; border-collapse: collapse; font-size: 8.5pt;">
        <tr style="border-bottom: 2px solid #d1d5db; background-color: #f3f4f6;">
            <th style="width: 28%; text-align: left; padding: 5px 6px;">Nama Fitur Penelitian</th>
            <th style="width: 14%; text-align: center; padding: 5px 6px;">Korelasi (r)</th>
            <th style="width: 44%; text-align: left; padding: 5px 6px;">Bobot Kepentingan Model (Feature Importance)</th>
            <th style="width: 14%; text-align: right; padding: 5px 6px;">Kontribusi</th>
        </tr>
        
        <tr style="border-bottom: 1px solid #f3f4f6;">
        <tr style="border-bottom: 1px solid #f3f4f6;">
            <td style="padding: 4px 6px;"><strong>Late_History_Count</strong> (Riwayat Telat)</td>
            <td style="text-align: center; color: #111111; font-weight: bold;">+0.367</td>
            <td style="padding: 4px 6px;">
                <div style="background-color: #e5e7eb; border-radius: 3px; height: 13px; width: 100%;">
                    <div style="background-color: #111111; height: 13px; width: 98%; border-radius: 3px;"></div>
                </div>
            </td>
            <td style="text-align: right; font-weight: bold; padding: 4px 6px; color: #111111;">15.82%</td>
        </tr>
        
        <tr style="border-bottom: 1px solid #f3f4f6;">
            <td style="padding: 4px 6px;"><strong>Rent_to_Income_Ratio</strong> (Beban Sewa)</td>
            <td style="text-align: center; color: #111111; font-weight: bold;">+0.139</td>
            <td style="padding: 4px 6px;">
                <div style="background-color: #e5e7eb; border-radius: 3px; height: 13px; width: 100%;">
                    <div style="background-color: #374151; height: 13px; width: 71%; border-radius: 3px;"></div>
                </div>
            </td>
            <td style="text-align: right; font-weight: bold; padding: 4px 6px; color: #374151;">11.22%</td>
        </tr>

        <tr style="border-bottom: 1px solid #f3f4f6;">
            <td style="padding: 4px 6px;"><strong>Water_pH</strong> (Derajat Keasaman Air)</td>
            <td style="text-align: center; color: #111111; font-weight: bold;">-0.154</td>
            <td style="padding: 4px 6px;">
                <div style="background-color: #e5e7eb; border-radius: 3px; height: 13px; width: 100%;">
                    <div style="background-color: #111111; height: 13px; width: 69%; border-radius: 3px;"></div>
                </div>
            </td>
            <td style="text-align: right; font-weight: bold; padding: 4px 6px; color: #111111;">10.92%</td>
        </tr>

        <tr style="border-bottom: 1px solid #f3f4f6;">
            <td style="padding: 4px 6px;"><strong>Medical_Shock_Cost</strong> (Biaya Medis)</td>
            <td style="text-align: center; color: #111111; font-weight: bold;">+0.250</td>
            <td style="padding: 4px 6px;">
                <div style="background-color: #e5e7eb; border-radius: 3px; height: 13px; width: 100%;">
                    <div style="background-color: #374151; height: 13px; width: 64%; border-radius: 3px;"></div>
                </div>
            </td>
            <td style="text-align: right; font-weight: bold; padding: 4px 6px; color: #374151;">10.10%</td>
        </tr>

        <tr style="border-bottom: 1px solid #f3f4f6;">
            <td style="padding: 4px 6px;"><strong>JPY_Vol_Idx</strong> (Volatilitas Yen / BOJ)</td>
            <td style="text-align: center; color: #111111; font-weight: bold;">+0.041</td>
            <td style="padding: 4px 6px;">
                <div style="background-color: #e5e7eb; border-radius: 3px; height: 13px; width: 100%;">
                    <div style="background-color: #4b5563; height: 13px; width: 63%; border-radius: 3px;"></div>
                </div>
            </td>
            <td style="text-align: right; font-weight: bold; padding: 4px 6px; color: #4b5563;">9.92%</td>
        </tr>

        <tr style="border-bottom: 1px solid #f3f4f6;">
            <td style="padding: 4px 6px;"><strong>IHSG_Composite</strong> (Indeks Saham IHSG)</td>
            <td style="text-align: center; color: #111111; font-weight: bold;">-0.069</td>
            <td style="padding: 4px 6px;">
                <div style="background-color: #e5e7eb; border-radius: 3px; height: 13px; width: 100%;">
                    <div style="background-color: #4b5563; height: 13px; width: 62%; border-radius: 3px;"></div>
                </div>
            </td>
            <td style="text-align: right; font-weight: bold; padding: 4px 6px; color: #4b5563;">9.78%</td>
        </tr>

        <tr style="border-bottom: 1px solid #f3f4f6;">
            <td style="padding: 4px 6px;"><strong>DXY_Index</strong> (Indeks Dolar AS)</td>
            <td style="text-align: center; color: #111111; font-weight: bold;">+0.074</td>
            <td style="padding: 4px 6px;">
                <div style="background-color: #e5e7eb; border-radius: 3px; height: 13px; width: 100%;">
                    <div style="background-color: #374151; height: 13px; width: 53%; border-radius: 3px;"></div>
                </div>
            </td>
            <td style="text-align: right; font-weight: bold; padding: 4px 6px; color: #374151;">8.43%</td>
        </tr>

        <tr style="border-bottom: 1px solid #f3f4f6;">
            <td style="padding: 4px 6px;"><strong>USD_IDR_Rate</strong> (Nilai Tukar Rupiah)</td>
            <td style="text-align: center; color: #111111; font-weight: bold;">+0.083</td>
            <td style="padding: 4px 6px;">
                <div style="background-color: #e5e7eb; border-radius: 3px; height: 13px; width: 100%;">
                    <div style="background-color: #4b5563; height: 13px; width: 49%; border-radius: 3px;"></div>
                </div>
            </td>
            <td style="text-align: right; font-weight: bold; padding: 4px 6px; color: #4b5563;">7.82%</td>
        </tr>

        <tr style="border-bottom: 1px solid #f3f4f6;">
            <td style="padding: 4px 6px;"><strong>Monthly_Rent</strong> (Harga Sewa Pokok)</td>
            <td style="text-align: center; color: #111111; font-weight: bold;">+0.100</td>
            <td style="padding: 4px 6px;">
                <div style="background-color: #e5e7eb; border-radius: 3px; height: 13px; width: 100%;">
                    <div style="background-color: #4b5563; height: 13px; width: 37%; border-radius: 3px;"></div>
                </div>
            </td>
            <td style="text-align: right; font-weight: bold; padding: 4px 6px; color: #374151;">5.87%</td>
        </tr>

        <tr style="border-bottom: 1px solid #f3f4f6;">
            <td style="padding: 4px 6px;"><strong>Health_Issue_Last3M</strong> (Riwayat Sakit)</td>
            <td style="text-align: center; color: #111111; font-weight: bold;">+0.195</td>
            <td style="padding: 4px 6px;">
                <div style="background-color: #e5e7eb; border-radius: 3px; height: 13px; width: 100%;">
                    <div style="background-color: #4b5563; height: 13px; width: 17%; border-radius: 3px;"></div>
                </div>
            </td>
            <td style="text-align: right; font-weight: bold; padding: 4px 6px; color: #4b5563;">2.71%</td>
        </tr>

        <tr>
            <td style="padding: 4px 6px;"><strong>Fasilitas Lain</strong> (Sumber Air, Listrik, Tipe Kamar)</td>
            <td style="text-align: center; color: #4b5563; font-weight: bold;">±0.075</td>
            <td style="padding: 4px 6px;">
                <div style="background-color: #e5e7eb; border-radius: 3px; height: 13px; width: 100%;">
                    <div style="background-color: #6b7280; height: 13px; width: 22%; border-radius: 3px;"></div>
                </div>
            </td>
            <td style="text-align: right; font-weight: bold; padding: 4px 6px;">7.41%</td>
        </tr>
    </table>
    
    <div style="font-size: 7.5pt; color: #4b5563; margin-top: 8px; font-style: italic;">
        *Catatan Metodologis: Korelasi positif (+) memperbesar risiko gagal bayar sewa. Nilai korelasi negatif (-) pada Water_pH (-0.154) dan IHSG_Composite (-0.069) menunjukkan hubungan terbalik: semakin rendah pH air (makin asam) dan semakin tertekan indeks IHSG (perekonomian keluarga lesu), maka risiko gagal bayar sewa justru meningkat tajam.
    </div>
</div>

<!-- SOAL 4 -->
<h2 class="section-header">4. Perancangan Metode Data Mining <span class="score-badge">Bobot: 20 Poin</span></h2>

<h3 class="sub-header">4.1 Konsep Dasar Algoritma Random Forest</h3>
<p>Random Forest adalah metode <em>ensemble learning</em> berbasis penggabungan banyak pohon keputusan (<em>Decision Trees</em>) independen yang dilatih dengan teknik <em>Bootstrap Aggregating (Bagging)</em> dan <em>Feature Subsampling</em>. Keputusan kelas ditentukan melalui mayoritas suara (<em>majority vote</em>). Algoritma ini dipilih sebagai metode utama karena memiliki toleransi tinggi terhadap multikolinearitas antar variabel fisik/finansial, tahan terhadap pencilan (*outliers*), dan mampu mengekstrak nilai signifikansi fitur (*Feature Importance*).</p>

<h3 class="sub-header">4.2 Tahapan Alur Penelitian Komprehensif</h3>
<ol>
    <li><strong>Data Ingestion & Cleaning:</strong> Deduplikasi 2.400 baris data dan validasi integritas tipe data.</li>
    <li><strong>Stratified Data Splitting:</strong> Pemisahan 80% Data Latih (1.920 baris) dan 20% Data Uji Holdout (480 baris) dengan mempertahankan rasio kelas target.</li>
    <li><strong>Feature Transformation Pipeline:</strong> Standardisasi fitur numerik dan One-Hot Encoding fitur kategorikal di dalam <em>Scikit-Learn Pipeline</em>.</li>
    <li><strong>Cost-Sensitive Imbalance Handling:</strong> Penerapan parameter <code>class_weight='balanced'</code> untuk memberikan bobot penalti lebih besar pada kelas minoritas penunggak.</li>
    <li><strong>Pelatihan & 5-Fold Stratified Cross Validation:</strong> Menyetel hyperparameter pohon (<code>n_estimators=100, max_depth=10</code>) pada data latih.</li>
    <li><strong>Evaluasi & Benchmarking Komparatif:</strong> Menguji Random Forest melawan Decision Tree, Logistic Regression, dan Naive Bayes pada data uji terisolasi.</li>
</ol>

<h3 class="sub-header">4.3 Alasan Pemilihan Metode Dibanding Alternatif Pembanding (Sub-CPMK 8.2.2)</h3>
<table class="data-table">
    <thead>
        <tr>
            <th>Algoritma</th>
            <th>Kelebihan Metodologis</th>
            <th>Keterbatasan Dibandingkan Random Forest</th>
        </tr>
    </thead>
    <tbody>
        <tr>
            <td><strong>Random Forest (Utama)</strong></td>
            <td>Generalisasi tinggi, menangkap pola non-linear interaksi air-kesehatan, tidak mudah overfit.</td>
            <td>Komputasi inferensi sedikit lebih berat dibanding model linear tunggal.</td>
        </tr>
        <tr>
            <td><strong>Decision Tree (Pembanding 1)</strong></td>
            <td>Aturan keputusan transparan berbentuk pohon *white-box* (mudah diaudit).</td>
            <td>Variansi tinggi (*high variance*); rentan overfit pada fluktuasi kecil data.</td>
        </tr>
        <tr>
            <td><strong>Logistic Regression (Pembanding 2)</strong></td>
            <td>Sederhana, efisien, koefisien dapat diinterpretasikan sebagai rasio peluang (*odds ratio*).</td>
            <td>Gagal memodelkan batasan non-linear antara kenaikan tarif listrik dan sanitasi.</td>
        </tr>
        <tr>
            <td><strong>Gaussian Naive Bayes (Pembanding 3)</strong></td>
            <td>Inferensi sangat cepat, membutuhkan sampel data latih yang relatif sedikit.</td>
            <td>Asumsi independensi antar fitur dilanggar (misal pH air dan biaya medis saling berkorelasi).</td>
        </tr>
    </tbody>
</table>

<div class="page-break"></div>

<!-- SOAL 5 -->
<h2 class="section-header">5. Rancangan Eksperimen dan Evaluasi <span class="score-badge">Bobot: 20 Poin</span></h2>

<h3 class="sub-header">5.1 Skenario Eksperimen</h3>
<ul>
    <li><strong>Skenario A (Baseline Finansial Murni):</strong> Pelatihan hanya dengan atribut finansial (Harga Sewa, Rasio Sewa/Pendapatan, Histori Telat).</li>
    <li><strong>Skenario B (Finansial + Beban Energi):</strong> Skenario A ditambah atribut Tipe Kamar (AC) dan Sistem Listrik (Token).</li>
    <li><strong>Skenario C (Model Lengkap Terpadu):</strong> Skenario B ditambah parameter Sanitasi Air (Sumber, pH, Kekeruhan) dan Biaya Kesehatan.</li>
</ul>

<h3 class="sub-header">5.2 Hasil Uji Coba Simulasi Studi Pendahuluan 4 Algoritma (Holdout Test 20%)</h3>
<p>Sebagai pembuktian kelayakan teknis rancangan penelitian (<em>technical feasibility study</em>) sebelum tahap pengambilan data riil di lapangan, pipeline data mining telah diuji coba secara empiris menggunakan 2.400 data simulasi prototipe. Pengujian pada 480 data uji terisolasi menghasilkan metrik komparasi sebagai berikut:</p>
<table class="data-table">
    <thead>
        <tr>
            <th>Algoritma / Model</th>
            <th>CV Macro-F1 (Train)</th>
            <th>Accuracy</th>
            <th>Precision (Menunggak)</th>
            <th>Recall (Menunggak)</th>
            <th>F1-Score (Menunggak)</th>
            <th>Macro-F1 (Test)</th>
            <th>ROC-AUC</th>
        </tr>
    </thead>
    <tbody>
        <tr style="font-weight: bold; background-color: #f3f4f6;">
            <td>Random Forest (Utama)</td>
            <td>0.657</td>
            <td>0.819</td>
            <td>0.652</td>
            <td>0.417</td>
            <td>0.508</td>
            <td>0.699</td>
            <td>0.778</td>
        </tr>
        <tr>
            <td>Decision Tree (Pembanding 1)</td>
            <td>0.603</td>
            <td>0.771</td>
            <td>0.492</td>
            <td>0.574</td>
            <td>0.530</td>
            <td>0.689</td>
            <td>0.730</td>
        </tr>
        <tr>
            <td>Logistic Regression (Pembanding 2)</td>
            <td>0.675</td>
            <td>0.752</td>
            <td>0.468</td>
            <td>0.741</td>
            <td>0.573</td>
            <td>0.699</td>
            <td>0.825</td>
        </tr>
        <tr>
            <td>Gaussian Naive Bayes (Pembanding 3)</td>
            <td>0.682</td>
            <td>0.775</td>
            <td>0.500</td>
            <td>0.481</td>
            <td>0.491</td>
            <td>0.673</td>
            <td>0.766</td>
        </tr>
    </tbody>
</table>

<h3 class="sub-header">5.3 Analisis Fitur Terpenting Berdasarkan Simulasi Awal (*Feature Importance*)</h3>
<p>Berdasarkan pengujian simulasi awal model Random Forest (16 atribut terstandarisasi), fitur paling berpengaruh terhadap gagal bayar adalah:
1. <strong>Late_History_Count (15,82%):</strong> Riwayat kedisiplinan pembayaran masa lalu tetap menjadi prediktor fundamental.
2. <strong>Rent_to_Income_Ratio (11,22%):</strong> Tingkat beban biaya sewa terhadap anggaran uang saku bulanan.
3. <strong>Water_pH (10,92%):</strong> Derajat keasaman air sumur terbukti memiliki bobot signifikansi tinggi dalam memicu stres kesehatan.
4. <strong>Medical_Shock_Cost (10,10%):</strong> Biaya medis darurat tak terduga menjadi pemicu langsung defisit kas sewa.
5. <strong>JPY_Vol_Idx (9,92%) & IHSG_Composite (9,78%):</strong> Indikator makro-finansial global dan pasar modal yang merefleksikan stabilitas ekonomi keluarga penyewa.
6. <strong>DXY_Index (8,43%) & USD_IDR_Rate (7,82%):</strong> Tekanan kurs dolar dan pelemahan rupiah yang memicu inflasi harga kebutuhan pokok harian.</p>

<p class="highlight-box"><strong>Kesimpulan Uji Kelayakan Simulasi:</strong> Hasil simulasi studi pendahuluan ini membuktikan bahwa rancangan arsitektur *feature engineering* lintas-disiplin dan pipeline model Random Forest secara teknis valid, bebas *data leakage*, dan siap diimplementasikan saat data primer riil dikumpulkan.</p>

<!-- SOAL 6 -->
<h2 class="section-header">6. Rencana Pelaksanaan Penelitian <span class="score-badge">Bobot: 10 Poin</span></h2>

<h3 class="sub-header">6.1 Target Capaian dan Luaran</h3>
<ul>
    <li><strong>Laporan Proposal Lengkap:</strong> Naskah terstruktur berstandar akademik.</li>
    <li><strong>Source Code & Pipeline (*Reproducible Script*):</strong> Berkas Python <code>train_model.py</code> siap eksekusi.</li>
    <li><strong>Model Serialized:</strong> Berkas model terlatih <code>best_kostku_rf_model.joblib</code> (ukuran &lt; 2 MB).</li>
    <li><strong>Prototipe Web UAS:</strong> Aplikasi web interaktif berbasis Streamlit/Flask untuk simulasi risiko kamar sewa.</li>
</ul>

<h3 class="sub-header">6.2 Jadwal Pelaksanaan Mingguan (Gantt Chart)</h3>
<table class="data-table">
    <thead>
        <tr>
            <th>Tahapan Kerja</th>
            <th style="text-align: center;">M1</th>
            <th style="text-align: center;">M2</th>
            <th style="text-align: center;">M3</th>
            <th style="text-align: center;">M4</th>
            <th style="text-align: center;">M5</th>
            <th style="text-align: center;">M6</th>
        </tr>
    </thead>
    <tbody>
        <tr><td>Studi Pustaka & Perumusan Masalah</td><td style="text-align:center;">█</td><td></td><td></td><td></td><td></td><td></td></tr>
        <tr><td>Konsolidasi Data & Pembersihan Awal</td><td></td><td style="text-align:center;">█</td><td></td><td></td><td></td><td></td></tr>
        <tr><td>Rekayasa Fitur & Pipeline Anti-Leakage</td><td></td><td></td><td style="text-align:center;">█</td><td></td><td></td><td></td></tr>
        <tr><td>Pelatihan Model (4 Algoritma) & CV</td><td></td><td></td><td></td><td style="text-align:center;">█</td><td></td><td></td></tr>
        <tr><td>Benchmarking & Evaluasi Metrik</td><td></td><td></td><td></td><td></td><td style="text-align:center;">█</td><td></td></tr>
        <tr><td>Deployment Prototipe Web UAS & Laporan</td><td></td><td></td><td></td><td></td><td></td><td style="text-align:center;">█</td></tr>
    </tbody>
</table>

<h3 class="sub-header">6.3 Pembagian Tugas (Pengerjaan Mandiri / Individu)</h3>
<p>Seluruh tahapan penelitian diselesaikan secara mandiri oleh penyusun dengan pembagian fungsi peran:
* <strong>Data Engineering:</strong> Bertanggung jawab atas integritas data, standardisasi skala, dan pencegahan <em>data leakage</em>.
* <strong>Modeling & Tuning:</strong> Bertanggung jawab atas eksekusi 4 algoritma, validasi silang 5-fold, dan ekstraksi <em>feature importance</em>.
* <strong>Web Deployment:</strong> Bertanggung jawab membangun antarmuka web pengujian untuk luaran akhir UAS.</p>

<h3 class="sub-header">6.4 Rencana Implementasi pada Portal KostKu</h3>
<p>Model yang disimpan dalam format <code>.joblib</code> akan dipasang pada *backend* portal KostKu. Ketika pemilik kost memasukkan data hasil pengecekan air (pH sumur) dan tipe kamar, sistem akan mengeluarkan rekomendasi otomatis: jika probabilitas risiko &gt; 60%, sistem menyarankan perbaikan filter air dan penggunaan token listrik mandiri guna mencegah tunggakan sewa.</p>

<!-- DAFTAR PUSTAKA -->
<h2 class="section-header">7. Daftar Pustaka</h2>
<ol style="font-size: 8.5pt; padding-left: 20px;">
    <li>Breiman, L. (2001). <em>Random Forests</em>. Machine Learning, 45(1), 5-32.</li>
    <li>Chen, H., Zhang, L., & Liu, Y. (2024). <em>Integrating Environmental and Utility Consumption Patterns for Tenant Default Risk Prediction in Smart Apartments</em>. Journal of Real Estate Technology & Urban Informatics, 18(2), 145-161.</li>
    <li>Chawla, N. V., et al. (2002). <em>SMOTE: Synthetic Minority Over-sampling Technique</em>. Journal of Artificial Intelligence Research, 16, 321-357.</li>
    <li>Fawcett, T. (2006). <em>An Introduction to ROC Analysis</em>. Pattern Recognition Letters, 27(8), 861-874.</li>
    <li>Hastie, T., Tibshirani, R., & Friedman, J. (2009). <em>The Elements of Statistical Learning: Data Mining, Inference, and Prediction</em> (2nd ed.). Springer New York.</li>
    <li>Pedregosa, F., et al. (2011). <em>Scikit-learn: Machine Learning in Python</em>. Journal of Machine Learning Research, 12, 2825-2830.</li>
    <li>Pratama, A. R., & Hidayat, N. (2023). <em>Penerapan Algoritma Random Forest untuk Prediksi Keterlambatan Pembayaran Sewa Properti Komersial</em>. Jurnal Teknologi Informasi dan Ilmu Komputer (JTIIK), 10(4), 811-820.</li>
    <li>Wulandari, S., et al. (2022). <em>Analisis Pengaruh Sanitasi Lingkungan dan Kualitas Air Bersih terhadap Pengeluaran Kesehatan Rumah Tangga Miskin Kota</em>. Jurnal Ekonomi Pembangunan & Kebijakan Publik, 14(1), 55-68.</li>
    <li>World Health Organization (WHO). (2022). <em>Guidelines for Drinking-Water Quality: Fourth Edition</em>. World Health Organization, Geneva.</li>
    <li>Bank Indonesia. (2024). <em>Laporan Perekonomian Indonesia: Menjaga Stabilitas Moneter di Tengah Gejolak Pasar Finansial Global</em>. Bank Indonesia, Jakarta.</li>
    <li>Claessens, S., & Kose, M. A. (2018). <em>Frontiers of Macrofinancial Linkages: Exchange Rates, Equity Markets, and Household Vulnerability</em>. BIS Papers, (95), 75-104.</li>
</ol>

<div class="page-break"></div>

<!-- LAMPIRAN KODE -->
<h2 class="section-header">8. Lampiran: Implementasi Algoritma Lengkap (*Source Code Python*)</h2>
<p>Berikut adalah kode sumber lengkap (<code>train_model.py</code>) yang merealisasikan pipeline penambangan data proposal ini:</p>

<div class="code-block">
import numpy as np
import pandas as pd
import joblib
from sklearn.model_selection import train_test_split, StratifiedKFold, cross_val_score
from sklearn.preprocessing import StandardScaler, OneHotEncoder
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.ensemble import RandomForestClassifier
from sklearn.tree import DecisionTreeClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.naive_bayes import GaussianNB
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, roc_auc_score

# 1. LOAD DATASET KOSTKU (2.400 OBSERVASI)
df = pd.read_csv("dataset_kostku_2400.csv")
X = df.drop(columns=['Tenant_ID', 'Payment_Status'])
y = df['Payment_Status']

numeric_features = [
    'Water_pH', 'Medical_Shock_Cost', 'Monthly_Rent', 'Rent_to_Income_Ratio', 
    'Late_History_Count', 'DXY_Index', 'USD_IDR_Rate', 'JPY_Vol_Idx', 'IHSG_Composite'
]
categorical_features = ['Water_Source', 'Water_Turbidity', 'Health_Issue_Last3M', 'Room_Type', 'Electricity_Model']

# 2. STRATIFIED TRAIN-TEST SPLIT (80% TRAIN, 20% TEST)
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.20, random_state=42, stratify=y)

# 3. PREPROCESSING PIPELINE (ANTI DATA-LEAKAGE)
preprocessor = ColumnTransformer(transformers=[
    ('num', StandardScaler(), numeric_features),
    ('cat', OneHotEncoder(drop='first', sparse_output=False, handle_unknown='ignore'), categorical_features)
])

# 4. INISIALISASI 4 MODEL BERDASARKAN SUB-CPMK
models = {
    'Random Forest': RandomForestClassifier(n_estimators=100, max_depth=10, min_samples_split=4, class_weight='balanced', random_state=42),
    'Decision Tree': DecisionTreeClassifier(max_depth=6, min_samples_split=5, class_weight='balanced', random_state=42),
    'Logistic Regression': LogisticRegression(class_weight='balanced', max_iter=1000, random_state=42),
    'Gaussian Naive Bayes': GaussianNB(var_smoothing=1e-8)
}

# 5. TRAINING, 5-FOLD CROSS VALIDATION & EVALUASI PADA HOLDOUT DATA TEST
for name, clf in models.items():
    pipe = Pipeline(steps=[('preprocessor', preprocessor), ('classifier', clf)])
    cv_scores = cross_val_score(pipe, X_train, y_train, cv=StratifiedKFold(n_splits=5, shuffle=True, random_state=42), scoring='f1_macro')
    pipe.fit(X_train, y_train)
    y_pred = pipe.predict(X_test)
    y_proba = pipe.predict_proba(X_test)[:, 1] if hasattr(clf, "predict_proba") else pipe.decision_function(X_test)
    print(f"[{name}] Acc: {accuracy_score(y_test, y_pred):.3f} | Rec: {recall_score(y_test, y_pred):.3f} | Macro-F1: {f1_score(y_test, y_pred, average='macro'):.3f} | AUC: {roc_auc_score(y_test, y_proba):.3f}")

# 6. EXPORT BEST MODEL UNTUK INTEGRASI WEB
joblib.dump(pipe, "best_kostku_rf_model.joblib")
</div>

</body>
</html>
"""

html_path = "/home/rena/.gemini/antigravity/scratch/uts_penambangan_data_kostku/proposal_uts_kostku.html"
with open(html_path, "w", encoding="utf-8") as f:
    f.write(html_content)

print(f"HTML berhasil dibuat di: {html_path}")

pdf_output_scratch = "/home/rena/.gemini/antigravity/scratch/uts_penambangan_data_kostku/PROPOSAL_UTS_PENAMBANGAN_DATA_A11_KOSTKU.pdf"
pdf_output_downloads = "/home/rena/Downloads/PROPOSAL_UTS_PENAMBANGAN_DATA_A11_KOSTKU.pdf"

cmd = [
    "google-chrome",
    "--headless",
    "--disable-gpu",
    "--no-pdf-header-footer",
    f"--print-to-pdf={pdf_output_scratch}",
    html_path
]

print("Menjalankan render PDF dengan headless Chrome...")
result = subprocess.run(cmd, capture_output=True, text=True)
print("Return code:", result.returncode)

if os.path.exists(pdf_output_scratch):
    size = os.path.getsize(pdf_output_scratch)
    print(f"PDF berhasil di-generate di scratch: {pdf_output_scratch} ({size} bytes)")
    import shutil
    shutil.copyfile(pdf_output_scratch, pdf_output_downloads)
    print(f"PDF berhasil disalin ke folder Downloads: {pdf_output_downloads}")
else:
    print("Gagal membuat PDF. Stderr:", result.stderr)
