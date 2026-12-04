# -*- coding: utf-8 -*-
"""
Rapport de nuit : rassemble les indicateurs d'une nuit a partir de :
- data2.xlsx             : duree de sommeil et efficacite (via main.py)
- datas/Checkme*.csv     : SpO2 et pouls (oxymetre Checkme O2)
- OSCAR (oscar.db)       : sessions PPC, pression, evenements respiratoires
- fichiers ResMed EVE/BRP : duree des hypopnees (debit brut)

fragment_nuit(date) produit le contenu d'une nuit, reutilise dans le graphique
(depliage au clic) et dans la page autonome de cette module.
Usage : python resume_nocturne.py [date AAAA-MM-JJ]
"""

import datetime as dt
import glob
import json
import os
import sqlite3
import sys
from html import escape
from pathlib import Path

import numpy as np
import pandas as pd

from main import MOIS, format_duree, lire_donnees

DOSSIER_PROJET = Path(__file__).resolve().parent
FICHIER_SOMMEIL = DOSSIER_PROJET / "data2.xlsx"
DOSSIER_CHECKME = DOSSIER_PROJET / "datas"
DOSSIER_OSCAR = Path.home() / "Documents" / "OSCAR20_Data"
DOSSIER_RESMED = DOSSIER_OSCAR / "Profiles" / "dam" / "ResMed_23183115911" / "Backup" / "DATALOG" / "2026"
FICHIER_RAPPORT = DOSSIER_PROJET / "resume_nocturne.html"

# Canaux OSCAR (channel_id) des evenements respiratoires
CANAL_APNEE_OBSTRUCTIVE = 4098
CANAL_HYPOPNEE = 4099

FREQ_DEBIT = 25  # Hz, canal Flow.40ms
SEUIL_HYPOPNEE = 0.7  # 30 % de reduction par rapport a la base
FENETRE_RECHERCHE_S = 40
DUREE_MIN_HYPOPNEE_S = 10


def charger_sommeil(date):
    """Duree de sommeil et temps au lit de la nuit, depuis data2.xlsx (calcul de main.py)."""
    for nuit in lire_donnees(FICHIER_SOMMEIL):
        if nuit["date"] == date:
            segments = nuit["segments"]
            # Nocturnal awakenings = gaps between sleep segments, in minutes since 20:00 (chart time base)
            eveils = [[round((fin - 20) % 24 * 60, 1), round((reprise - 20) % 24 * 60, 1)]
                      for (_, fin), (reprise, _) in zip(segments, segments[1:])]
            return {"sommeil_h": nuit["sommeil"], "au_lit_h": nuit["lit"], "efficacite": nuit["eff"],
                    "eveils": eveils}
    return None


def repartition_spo2(spo2):
    """Duree (s) et part (%) des mesures dans chaque intervalle de saturation."""
    total = len(spo2)
    intervalles = {
        "95 % – 100 %": (spo2 >= 95),
        "90 % – 94 %": (spo2 >= 90) & (spo2 < 95),
        "< 90 %": (spo2 < 90),
    }
    return {
        nom: {"duree_s": int(masque.sum()) * 2, "part": masque.sum() / total * 100}
        for nom, masque in intervalles.items()
    }


SEUIL_PIC_BPM = 15  # au-dessus de la mediane
DUREE_MIN_PIC_S = 10


def statistiques_pouls(pouls):
    """Statistiques du pouls : centrale, dispersion, temps par intervalle, pics."""
    mediane = np.median(pouls)
    seuil = mediane + SEUIL_PIC_BPM
    en_pic = pouls > seuil
    nb_pics = 0
    longueur = 0
    for val in list(en_pic) + [False]:
        if val:
            longueur += 1
        else:
            if longueur * 2 >= DUREE_MIN_PIC_S:
                nb_pics += 1
            longueur = 0
    total = len(pouls)
    intervalles = {
        "< 50 bpm": pouls < 50,
        "50 – 69 bpm": (pouls >= 50) & (pouls < 70),
        "≥ 70 bpm": pouls >= 70,
    }
    return {
        "moyenne": pouls.mean(),
        "mediane": mediane,
        "min": pouls.min(),
        "max": pouls.max(),
        "ecart_type": pouls.std(),
        "repartition": {
            nom: {"duree_s": int(masque.sum()) * 2, "part": masque.sum() / total * 100}
            for nom, masque in intervalles.items()
        },
        "seuil_pic": seuil,
        "nb_pics": nb_pics,
    }


def charger_checkme(date):
    """SpO2 et pouls du fichier Checkme qui commence la nuit de cette date (vers 22h)."""
    for chemin in sorted(glob.glob(str(DOSSIER_CHECKME / "*.csv"))):
        df = pd.read_csv(chemin, encoding="utf-8-sig", header=0)
        df.columns = ["temps", "spo2", "pouls", "mvt"]
        temps = pd.to_datetime(df["temps"], format="%H:%M:%S %d/%m/%Y")
        if temps.iloc[0].date() != date or temps.iloc[0].hour < 20:
            continue
        valides = df[(df["spo2"] != "- -") & (df["pouls"] != "- -")].copy()
        spo2 = valides["spo2"].astype(float).to_numpy()
        pouls = valides["pouls"].astype(float).to_numpy()
        origine = dt.datetime.combine(date, dt.time(20))
        minutes = (temps - origine).dt.total_seconds() / 60
        spo2_serie = pd.to_numeric(df["spo2"], errors="coerce")
        pouls_serie = pd.to_numeric(df["pouls"], errors="coerce")
        serie = [
            [round(m, 3), None if pd.isna(a) else a, None if pd.isna(b) else b]
            for m, a, b in zip(minutes, spo2_serie, pouls_serie)
        ]
        return {
            "serie": serie,
            "spo2_moy": spo2.mean(),
            "spo2_mediane": np.median(spo2),
            "spo2_min": spo2.min(),
            "t90_s": int((spo2 < 90).sum()) * 2,
            "t88_s": int((spo2 < 88).sum()) * 2,
            "t94_s": int((spo2 < 94).sum()) * 2,
            "repartition": repartition_spo2(spo2),
            "stats_pouls": statistiques_pouls(pouls),
            "pouls_moy": pouls.mean(),
            "pouls_min": pouls.min(),
            "pouls_max": pouls.max(),
        }
    return None


def charger_oscar(date):
    """Sessions PPC de la nuit (debut entre 18h la veille et 12h le lendemain)."""
    debut = dt.datetime.combine(date, dt.time(18)).astimezone(dt.timezone.utc)
    fin = (dt.datetime.combine(date, dt.time(12)) + dt.timedelta(days=1)).astimezone(dt.timezone.utc)
    if not (DOSSIER_OSCAR / "oscar.db").exists():
        print(f"Avertissement : base OSCAR introuvable ({DOSSIER_OSCAR / 'oscar.db'}), nuit du {date} sans données PPC.")
        return None
    c = sqlite3.connect(f"file:{DOSSIER_OSCAR / 'oscar.db'}?mode=ro", uri=True)
    sessions = c.execute(
        "select id, start_time, end_time from sessions where start_time between ? and ? order by start_time",
        (debut.timestamp() * 1000, fin.timestamp() * 1000),
    ).fetchall()
    ids = [s[0] for s in sessions]
    if not ids:
        return None
    marques = ",".join("?" * len(ids))
    heures, pression_p95 = c.execute(
        f"select sum(hours_used), max(pressure_95th) from session_summaries where session_id in ({marques})",
        ids,
    ).fetchone()
    evenements = c.execute(
        f"select channel_id, start_time, duration from respiratory_events where session_id in ({marques}) order by start_time",
        ids,
    ).fetchall()
    return {
        "heures_utilisation": heures,
        "pression_p95": pression_p95,
        "evenements": [(canal, local(t), duree) for canal, t, duree in evenements],
    }


def local(ms):
    """Epoch en millisecondes -> datetime locale naive."""
    return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).astimezone().replace(tzinfo=None)


def debit_brp(chemin):
    """Debit (L/s) du fichier BRP, converti depuis les valeurs numeriques EDF."""
    d = open(chemin, "rb").read()
    ns = int(d[252:256])
    o_nsamp = 256 + ns * 216
    nsamp = [int(d[o_nsamp + i * 8:o_nsamp + (i + 1) * 8]) for i in range(ns)]
    o_pmin = 256 + ns * (16 + 80 + 8)
    o_pmax, o_dmin, o_dmax = o_pmin + ns * 8, o_pmin + ns * 16, o_pmin + ns * 24
    pmin, pmax = float(d[o_pmin:o_pmin + 8]), float(d[o_pmax:o_pmax + 8])
    dmin, dmax = float(d[o_dmin:o_dmin + 8]), float(d[o_dmax:o_dmax + 8])
    nrec = int(d[236:244])
    entete = 256 + ns * 256
    taille = sum(nsamp) * 2
    morceaux = [np.frombuffer(d[entete + r * taille: entete + r * taille + nsamp[0] * 2], dtype="<i2")
                for r in range(nrec)]
    brut = np.concatenate(morceaux).astype(float)
    return (brut - dmin) * (pmax - pmin) / (dmax - dmin) + pmin


def debut_fichier_resmed(chemin):
    """Date de debut d'un fichier ResMed, d'apres son nom (AAAAMMJJ_HHMMSS_...)."""
    nom = os.path.basename(chemin)
    return dt.datetime.strptime(nom[:15], "%Y%m%d_%H%M%S")


def fichier_brp_couvrant(instant):
    """Fichier BRP dont l'enregistrement contient l'instant donne (le plus recent avant lui)."""
    choisi = None
    for chemin in sorted(glob.glob(str(DOSSIER_RESMED / "*_BRP.edf"))):
        if debut_fichier_resmed(chemin) <= instant:
            choisi = chemin
    return choisi


def enveloppe(debit):
    """Amplitude du debit : maximum de la valeur absolue sur une fenetre de 1 s."""
    a = np.abs(debit)
    w = FREQ_DEBIT
    rembourre = np.pad(a, (w // 2, w // 2), mode="edge")
    return np.array([rembourre[k:k + w].max() for k in range(len(a))])


def duree_hypopnee(instant, chemin_brp):
    """Duree (s) de la baisse de debit de 30 % autour du repere OSCAR, ou None si non confirmee."""
    debit = debit_brp(chemin_brp)
    t0 = debut_fichier_resmed(chemin_brp)
    env = enveloppe(debit)
    i = int((instant - t0).total_seconds() * FREQ_DEBIT)
    fen = FENETRE_RECHERCHE_S * FREQ_DEBIT
    ref = np.concatenate([env[max(0, i - 120 * FREQ_DEBIT):max(0, i - fen)],
                          env[i + fen:i + 120 * FREQ_DEBIT]])
    seuil = SEUIL_HYPOPNEE * np.median(ref)
    lo, hi = max(0, i - fen), min(len(env), i + fen)
    bas = env[lo:hi] < seuil
    meilleure = 0
    k = 0
    while k < len(bas):
        if bas[k]:
            j = k
            while j < len(bas) and bas[j]:
                j += 1
            meilleure = max(meilleure, j - k)
            k = j
        else:
            k += 1
    duree = meilleure / FREQ_DEBIT
    return duree if duree >= DUREE_MIN_HYPOPNEE_S else None


def evenements_detailles(evenements):
    """Evenements avec type, heure, duree et source : apnee (OSCAR), hypopnee (debit)."""
    resultat = []
    for canal, instant, duree in evenements:
        if canal == CANAL_APNEE_OBSTRUCTIVE:
            resultat.append({"type": "Apnée obstructive", "heure": instant, "duree_s": duree,
                             "source": "OSCAR"})
        elif canal == CANAL_HYPOPNEE:
            chemin = fichier_brp_couvrant(instant)
            if chemin is None:
                resultat.append({"type": "Hypopnée", "heure": instant, "duree_s": None,
                                 "source": "débit non disponible"})
                continue
            duree_debit = duree_hypopnee(instant, chemin)
            resultat.append({"type": "Hypopnée", "heure": instant, "duree_s": duree_debit,
                             "source": "débit (estimée)" if duree_debit else "non confirmée"})
    return resultat


# --- Mise en forme -------------------------------------------------------------------------

JS_RAPPORT = """
const T_DEBUT = 120, T_FIN = 630; // minutes depuis 20h : 22h00 a 06h30

function tracer(canvas, serie, eveils, indice, ymin, ymax, pas, couleur, seuils) {
  const w = canvas.clientWidth;
  if (!w) return; // element masque (rapport replie)
  const h = 220, dpr = window.devicePixelRatio || 1;
  canvas.width = w * dpr; canvas.height = h * dpr; canvas.style.height = h + 'px';
  const g = canvas.getContext('2d');
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.clearRect(0, 0, w, h);
  const m = { l: 40, r: 12, t: 10, b: 24 };
  const pw = w - m.l - m.r, ph = h - m.t - m.b;
  const X = t => m.l + (t - T_DEBUT) / (T_FIN - T_DEBUT) * pw;
  const Y = v => m.t + (ymax - v) / (ymax - ymin) * ph;

  g.font = '11px system-ui, sans-serif';
  g.textBaseline = 'middle';
  g.strokeStyle = '#e2e8f0'; g.fillStyle = '#475569';
  for (let v = ymin; v <= ymax; v += pas) {
    g.beginPath(); g.moveTo(m.l, Y(v)); g.lineTo(m.l + pw, Y(v)); g.stroke();
    g.textAlign = 'right'; g.fillText(v, m.l - 6, Y(v));
  }
  g.textBaseline = 'alphabetic'; g.textAlign = 'center';
  for (let h2 = 22; h2 <= 30; h2++) {
    const t = h2 * 60 - 1200;
    if (t < T_DEBUT || t > T_FIN) continue;
    g.beginPath(); g.moveTo(X(t), m.t); g.lineTo(X(t), m.t + ph); g.strokeStyle = '#eef2f7'; g.stroke();
    g.fillStyle = '#475569'; g.fillText((h2 % 24) + 'h', X(t), h - 6);
  }

  // Light veil over nocturnal awakenings
  g.fillStyle = 'rgba(100, 116, 139, 0.12)';
  eveils.forEach(([t0, t1]) => {
    const a = Math.max(t0, T_DEBUT), b = Math.min(t1, T_FIN);
    if (b > a) g.fillRect(X(a), m.t, X(b) - X(a), ph);
  });

  seuils.forEach(([v, c2]) => {
    g.setLineDash([5, 4]); g.strokeStyle = c2; g.beginPath();
    g.moveTo(m.l, Y(v)); g.lineTo(m.l + pw, Y(v)); g.stroke(); g.setLineDash([]);
  });

  g.strokeStyle = couleur; g.lineWidth = 1.2; g.beginPath();
  let ouvert = false;
  serie.forEach(p => {
    const t = p[0], v = p[indice];
    if (t < T_DEBUT || t > T_FIN || v === null) { ouvert = false; return; }
    if (!ouvert) { g.moveTo(X(t), Y(v)); ouvert = true; } else { g.lineTo(X(t), Y(v)); }
  });
  g.stroke();
}

function dessinerRapport(rapport) {
  const source = rapport.querySelector('script[type="application/json"]');
  if (!source) return;
  const donnees = JSON.parse(source.textContent);
  const serie = donnees.serie, eveils = donnees.eveils || [];
  const spo2 = rapport.querySelector('canvas.spo2');
  const pouls = rapport.querySelector('canvas.pouls');
  if (spo2) tracer(spo2, serie, eveils, 1, 80, 100, 5, '#2a78d6', [[90, '#f59e0b'], [88, '#ef4444']]);
  if (pouls) tracer(pouls, serie, eveils, 2, 40, 100, 20, '#ef4444', []);
}

function rafraichirRapports() {
  document.querySelectorAll('.rapport').forEach(r => {
    const details = r.closest('details');
    if (!details || details.open) dessinerRapport(r);
  });
}

// Le evenement 'toggle' ne remonte pas : on l'ecoute en phase de capture.
document.addEventListener('toggle', e => {
  if (e.target.tagName === 'DETAILS' && e.target.open) {
    const r = e.target.querySelector('.rapport');
    if (r) dessinerRapport(r);
  }
}, true);
window.addEventListener('resize', rafraichirRapports);
rafraichirRapports();
"""

CSS_RAPPORT = """
  .rapport { font-size: 13px; color: #1e293b; }
  .cartes { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 10px; margin-bottom: 14px; }
  .carte { background: #e8f1fb; border: 1px solid #c9dcf2; border-radius: 10px; padding: 10px 14px; }
  .carte .titre { font-size: 12px; color: #334155; }
  .carte .valeur { font-size: 22px; font-weight: 600; color: #0f2a4a; margin: 2px 0; }
  .carte .detail { font-size: 12px; color: #475569; }
  .courbes { background: #fff; border: 1px solid #c9dcf2; border-radius: 10px; padding: 10px 14px; margin-bottom: 14px; }
  .courbes h2 { font-size: 14px; margin: 6px 0 4px; color: #0f2a4a; }
  .courbes canvas { display: block; width: 100%; }
  .tableaux { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 10px; }
  .tableau { background: #fff; border: 1px solid #c9dcf2; border-radius: 10px; overflow: hidden; }
  .tableau h2 { margin: 0; padding: 9px 12px; font-size: 14px; background: #0f2a4a; color: #fff; }
  .tableau table { width: 100%; border-collapse: collapse; }
  .tableau td { padding: 6px 12px; border-top: 1px solid #e2e8f0; }
  .tableau td + td { text-align: right; font-weight: 600; }
  .tableau tr:nth-child(even) td { background: #f5f9fe; }
  .note { font-size: 11px; color: #92400e; font-weight: 400; }
"""

CSS_PAGE = """
  body { margin: 0; padding: 16px; background: #0b1220; color: #1e293b;
         font-family: system-ui, sans-serif; font-size: 13px; }
  .entete { background: #0f2a4a; color: #fff; border-radius: 10px; padding: 14px 18px; margin-bottom: 14px; }
  .entete h1 { margin: 0; font-size: 20px; font-weight: 600; }
  .entete p { margin: 4px 0 0; opacity: .85; }
"""


def fr(x, decimales=1):
    """Nombre au format francais (virgule decimale)."""
    return f"{x:.{decimales}f}".replace(".", ",")


def duree_secondes(s):
    """Duree en secondes -> '6 h 16 min' au-dela d'une heure, sinon '376 min 52 s'."""
    m, sec = int(s // 60), int(s % 60)
    if m >= 60:
        return f"{m // 60} h {m % 60:02d} min"
    return f"{m} min {sec:02d} s" if m else f"{sec} s"


def carte(titre, valeur, detail):
    return (f'<div class="carte"><div class="titre">{escape(titre)}</div>'
            f'<div class="valeur">{valeur}</div><div class="detail">{escape(detail)}</div></div>')


def tableau(titre, lignes):
    corps = "".join(f'<tr><td>{escape(label)}</td><td>{valeur}</td></tr>' for label, valeur in lignes)
    return f'<div class="tableau"><h2>{escape(titre)}</h2><table>{corps}</table></div>'


def fragment_nuit(date):
    """Contenu HTML du rapport d'une nuit (sans en-tete de page), pour depliage ou page autonome."""
    sam = charger_sommeil(date)
    if not sam:
        return ""
    ck = charger_checkme(date)
    osc = charger_oscar(date)

    couche, lever = sam["au_lit_h"]
    heures_lit = (lever - couche) % 24
    sommeil = sam["sommeil_h"]

    cartes = [carte("Durée de sommeil", format_duree(sommeil), f"(sur {format_duree(heures_lit)} au lit)")]
    if ck:
        cartes += [
            carte("SpO₂ moyenne", f"{fr(ck['spo2_moy'])} %", f"(médiane : {ck['spo2_mediane']:.0f} %)"),
            carte("SpO₂ minimale", f"{ck['spo2_min']:.0f} %",
                  f"(T90 : {duree_secondes(ck['t90_s'])} ; T88 : {duree_secondes(ck['t88_s'])})"),
            carte("Pouls moyen", f"{ck['pouls_moy']:.0f} BPM",
                  f"(min : {ck['pouls_min']:.0f}, max : {ck['pouls_max']:.0f})"),
        ]

    evenements = evenements_detailles(osc["evenements"]) if osc else []
    nb_ao = sum(1 for e in evenements if e["type"] == "Apnée obstructive")
    nb_hyp = sum(1 for e in evenements if e["type"] == "Hypopnée")
    hyp_non_confirmee = sum(1 for e in evenements if e["source"] == "non confirmée")
    if osc:
        heures_ppc = osc["heures_utilisation"]
        iah = (nb_ao + nb_hyp) / heures_ppc
        cartes.append(carte("IAH résiduel (PPC)", f"{fr(iah)} /h", "(objectif < 5)"))

    blocs = [f'<div class="cartes">{"".join(cartes)}</div>']

    if ck:
        blocs.append(
            '<div class="courbes">'
            '<h2>Saturation en oxygène (SpO₂)</h2><canvas class="spo2"></canvas>'
            '<h2>Fréquence cardiaque (BPM)</h2><canvas class="pouls"></canvas>'
            '</div>'
        )

    tables = []
    if ck:
        tables.append(tableau("Données Saturation (Checkme)", [
            ("SpO₂ moyenne", f"{fr(ck['spo2_moy'])} %"),
            ("SpO₂ médiane", f"{ck['spo2_mediane']:.0f} %"),
            ("SpO₂ minimale", f"{ck['spo2_min']:.0f} %"),
            *[
                (nom, f"{duree_secondes(r['duree_s'])} ({fr(r['part'])} %)")
                for nom, r in ck["repartition"].items()
            ],
        ]))
    if ck:
        sp = ck["stats_pouls"]
        tables.append(tableau("Données BPM (Checkme)", [
            ("Moyenne", f"{fr(sp['moyenne'])} bpm"),
            ("Médiane", f"{sp['mediane']:.0f} bpm"),
            ("Intervalle (min – max)", f"{sp['min']:.0f} – {sp['max']:.0f} bpm"),
            ("Écart-type", f"{fr(sp['ecart_type'])} bpm"),
            *[
                (nom, f"{duree_secondes(r['duree_s'])} ({fr(r['part'])} %)")
                for nom, r in sp["repartition"].items()
            ],
            ("Pics (> médiane + 15 bpm, ≥ 10 s)", str(sp["nb_pics"])),
        ]))
    if osc:
        tables.append(tableau("Données PPC (OSCAR)", [
            ("Durée d'utilisation", format_duree(heures_ppc)),
            ("Pression P95", f"{fr(osc['pression_p95'])} cmH₂O"),
            ("Apnées obstructives", f"{nb_ao} ({fr(nb_ao / heures_ppc)} /h)"),
            ("Hypopnées", f"{nb_hyp} ({fr(nb_hyp / heures_ppc)} /h)"
                          + (f' <span class="note">dont {hyp_non_confirmee} non confirmée</span>'
                             if hyp_non_confirmee else "")),
            ("IAH résiduel", f"{fr(iah)} /h"),
        ]))
    if tables:
        blocs.append(f'<div class="tableaux">{"".join(tables)}</div>')

    donnees = ""
    if ck:
        donnees = ('<script type="application/json">'
                   + json.dumps({"serie": ck["serie"], "eveils": sam["eveils"]}, separators=(",", ":"))
                   + "</script>")
    return f'<div class="rapport">{"".join(blocs)}{donnees}</div>'


def titre_nuit(date):
    lendemain = date + dt.timedelta(days=1)
    return (f"Nuit du {date.day} {MOIS[date.month - 1]} {date.year} "
            f"au {lendemain.day} {MOIS[lendemain.month - 1]} {lendemain.year}")


def construire_page(date):
    """Page HTML autonome du rapport d'une nuit."""
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Rapport de suivi du sommeil</title>
<style>{CSS_PAGE}{CSS_RAPPORT}</style>
</head>
<body>
<div class="entete">
<h1>Rapport de suivi du sommeil</h1>
<p>{escape(titre_nuit(date))}</p>
</div>
{fragment_nuit(date)}
<script>{JS_RAPPORT}</script>
</body>
</html>
"""


def main():
    date = dt.date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else dt.date(2026, 11, 19)
    FICHIER_RAPPORT.write_text(construire_page(date), encoding="utf-8")
    print(f"Rapport enregistré : {FICHIER_RAPPORT}")


if __name__ == "__main__":
    main()
