# -*- coding: utf-8 -*-
"""
Graphique des nuits (temps au lit / sommeil / efficacité) depuis un fichier XLSX.
Sortie : une page HTML5 autonome (mise en page en HTML/CSS, sans image).
Dependances : pip install pandas openpyxl ephem
Usage       : python main.py [chemin_du_fichier.xlsx]
Sortie      : graphique_sommeil.html
"""

import datetime as dt
import sys
from html import escape

import ephem
import pandas as pd

FICHIER_XLSX = sys.argv[1] if len(sys.argv) > 1 else "data2.xlsx"
FICHIER_HTML = "graphique_sommeil.html"

C_FOND = "#151515"
C_TEXTE = "#c3c2b7"
C_LIT = "#1a2e45"
C_SOMMEIL = "#2a78d6"
C_ROUGE = "#ec7e7e"
C_NAGE = "#38bdf8"
C_LUNE = "#f5c542"
C_CUMUL = "#f472b6"
C_CAFE = "#ef4444"
C_VERT = "#6ee7a0"
C_POINT_VIDE = "#3a3a3a"

JOURS = ["lun", "mar", "mer", "jeu", "ven", "sam", "dim"]
MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]
GRADUATIONS = ["21h", "23h", "1h", "3h", "5h", "7h", "9h"]

# Repères affichés dans la colonne de marques, un emplacement fixe par repère :
# (clé de la nuit, couleur, forme, libellé de légende). Les emplacements restants sont réservés.
REPERES = [
    ("pleine_lune", C_LUNE, "rond", "Pleine lune"),
    ("weekend", C_TEXTE, "carre", "Week-End"),
    ("nage", C_NAGE, "carre", "Natation la veille"),
    ("cafe", C_CAFE, "carre", "1 Café la veille"),
]
NB_EMPLACEMENTS = 7


def parse_heure(v):
    if v is None or pd.isna(v):
        return None
    if isinstance(v, (dt.datetime, dt.time)):
        return v.hour + v.minute / 60.0 + v.second / 3600.0
    s = str(v).strip().lower().replace(" ", "").replace(",", ".")
    if not s or s in ("nan", "nat", "none"):
        return None
    try:
        if "min" in s:
            return float(s.replace("min", "")) / 60.0
        if "h" in s:
            parties = s.split("h")
            h = float(parties[0]) if parties[0] else 0.0
            m = float(parties[1]) if len(parties) > 1 and parties[1] else 0.0
            return h + m / 60.0
        return float(s)
    except (ValueError, TypeError):
        return None


def parse_date(v):
    if pd.isna(v):
        return None
    if isinstance(v, pd.Timestamp):
        return v.date()
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, (int, float)) and not pd.isna(v):
        return (dt.datetime(1899, 12, 30) + dt.timedelta(days=float(v))).date()
    return pd.to_datetime(v).date()


def parse_note(v):
    """Rating from 1 to 5, or None if missing or out of range."""
    try:
        n = int(round(float(v)))
    except (TypeError, ValueError):
        return None
    return n if 1 <= n <= 5 else None


def en_utc(d):
    """Convertit une date/heure locale naive en date ephem (UTC)."""
    return ephem.Date(d.astimezone(dt.timezone.utc).replace(tzinfo=None))


def pleine_lune_dans(debut, fin):
    """Vrai si une pleine lune survient entre debut et fin (heures locales)."""
    return ephem.next_full_moon(en_utc(debut)) <= en_utc(fin)


def nuit_pleine_lune(date):
    """Une nuit est une nuit de pleine lune si la pleine lune tombe entre midi ce jour-la et midi le lendemain."""
    midi = dt.datetime.combine(date, dt.time(12))
    return pleine_lune_dans(midi, midi + dt.timedelta(hours=24))


def colonne(df, *mots):
    for c in df.columns:
        cl = str(c).lower()
        if all(m in cl for m in mots):
            return c
    raise KeyError(f"colonne introuvable: {mots}")


def h21(h):
    return (h - 21.0) % 24.0


def format_duree(h):
    hh = int(h)
    mm = int(round((h - hh) * 60))
    if mm == 60:
        hh, mm = hh + 1, 0
    return f"{hh}h{mm:02d}"


def lire_donnees(fichier):
    df = pd.read_excel(fichier)
    c_jour = colonne(df, "jour")
    c_couche = colonne(df, "couch")
    c_endo = colonne(df, "endorm")
    c_rev = colonne(df, "heure", "veil")
    c_duree = colonne(df, "dur", "veil")
    c_lever = colonne(df, "lever")
    c_sport = colonne(df, "sport")
    c_cafe = colonne(df, "caf")
    c_qualite = colonne(df, "qualit")
    c_forme = colonne(df, "forme")

    nuits = []
    for _, row in df.iterrows():
        couche = parse_heure(row.get(c_couche))
        lever = parse_heure(row.get(c_lever))
        if couche is None or lever is None:
            continue
        matin = parse_date(row[c_jour])
        if matin is None:
            continue
        # The Excel "Jour" column holds the wake-up date; a night is identified by its evening date.
        date = matin - dt.timedelta(days=1)
        endo = parse_heure(row.get(c_endo)) or 0.0
        rev = parse_heure(row.get(c_rev))
        duree_rev = parse_heure(row.get(c_duree)) or 0.0
        v_sport = row.get(c_sport)
        nage = isinstance(v_sport, str) and "nage" in v_sport.lower()
        cafe = parse_heure(row.get(c_cafe)) is not None
        qualite = parse_note(row.get(c_qualite))
        forme = parse_note(row.get(c_forme))

        au_lit = (lever - couche) % 24.0
        sommeil = au_lit - endo - duree_rev
        eff = 100.0 * sommeil / au_lit if au_lit > 0 else 0.0

        debut = couche + endo
        segments = []
        if rev is not None and duree_rev > 0:
            segments.append((debut, rev))
            segments.append((rev + duree_rev, lever))
        else:
            segments.append((debut, lever))

        nuits.append({
            "date": date,
            "label": f"{JOURS[date.weekday()]} {date:%d/%m} → {JOURS[matin.weekday()]} {matin:%d/%m}",
            "weekend": date.weekday() in (4, 5),  # nights Fri->Sat and Sat->Sun
            "nage": nage,
            "cafe": cafe,
            "pleine_lune": nuit_pleine_lune(date),
            "lit": (couche, lever),
            "segments": segments,
            "sommeil": sommeil,
            "eff": eff,
            "qualite": qualite,
            "forme": forme,
        })
    return nuits


def cumul_hebdo(nuits):
    """Pour chaque dimanche, somme des heures de sommeil du lundi au dimanche (semaines completes seulement)."""
    cumuls = {}
    for nuit in nuits:
        if nuit["date"].weekday() == 6:
            lundi = nuit["date"] - dt.timedelta(days=6)
            semaine = [autre["sommeil"] for autre in nuits if lundi <= autre["date"] <= nuit["date"]]
            if len(semaine) == 7:
                cumuls[nuit["date"]] = sum(semaine)
    return cumuls


def pct(h):
    """Position sur l'axe 0 a 12 (21h a 9h) en pourcentage de la largeur de la frise."""
    return f"{h / 12.0 * 100:.3f}%"


def html_frise(nuit):
    """Contenu de la frise horaire d'une nuit : grille, barres de temps au lit et de sommeil, repères."""
    lit0, lit1 = nuit["lit"]
    grilles = "".join(
        f'<span class="grille" style="left:{pct(h) if h < 12 else "calc(100% - 1px)"}"></span>'
        for h in range(13)
    )

    barres = []

    def barre(x0, x1, couleur):
        if x1 > x0:
            barres.append(
                f'<span class="barre" style="left:{pct(x0)};width:{pct(x1 - x0)};background:{couleur}"></span>'
            )

    barre(h21(lit0), h21(lit1), C_LIT)
    for s0, s1 in nuit["segments"]:
        barre(h21(s0), h21(s1), C_SOMMEIL)

    return grilles + "".join(barres)


def html_marques(nuit):
    """Colonne des repères : un emplacement fixe par repère, les emplacements libres restent vides."""
    cases = []
    for index in range(NB_EMPLACEMENTS):
        if index < len(REPERES) and nuit[REPERES[index][0]]:
            _, couleur, forme, _ = REPERES[index]
            cases.append(f'<span class="case"><span class="marque {forme}" style="background:{couleur}"></span></span>')
        else:
            cases.append('<span class="case"></span>')
    return f'<div class="marques">{"".join(cases)}</div>'


def html_nom(date):
    """Night name split into fixed-width cells so arrows and slashes line up across rows."""
    matin = date + dt.timedelta(days=1)
    return (
        f'<span class="nom">'
        f'<span class="jour">{JOURS[date.weekday()]}</span><span class="date">{date:%d/%m}</span>'
        f'<span class="fleche">→</span>'
        f'<span class="jour">{JOURS[matin.weekday()]}</span><span class="date">{matin:%d/%m}</span>'
        f'</span>'
    )


def html_jauge(note):
    """Five dots, the first `note` ones filled; colour depends on the rating."""
    if note is None:
        return '<span class="jauge"></span>'
    couleur = C_ROUGE if note <= 2 else (C_TEXTE if note == 3 else C_VERT)
    points = "".join(
        f'<i style="background:{couleur if i < note else C_POINT_VIDE}"></i>' for i in range(5)
    )
    return f'<span class="jauge" title="{note}/5">{points}</span>'


def html_ligne(nuit, cumul, rapport):
    """Une nuit : la ligne se deplie pour afficher son rapport."""
    classe_eff = "eff bas" if nuit["eff"] < 85 else "eff"
    cellule_cumul = f'<span class="cumul">{format_duree(cumul)}</span>' if cumul is not None else '<span></span>'
    return (
        f'<details class="nuit"><summary class="ligne">'
        f'{html_nom(nuit["date"])}'
        f'{html_marques(nuit)}'
        f'<div class="frise">{html_frise(nuit)}</div>'
        f'<span class="duree">{format_duree(nuit["sommeil"])}</span>'
        f'{cellule_cumul}'
        f'<span class="{classe_eff}">{nuit["eff"]:.0f} %</span>'
        f'{html_jauge(nuit["qualite"])}{html_jauge(nuit["forme"])}'
        f'</summary>{rapport}</details>'
    )


def html_axe():
    graduations = "".join(
        f'<span class="tick" style="left:{pct(h)}">{texte}</span>'
        for h, texte in zip(range(0, 13, 2), GRADUATIONS)
    )
    return (
        '<div class="ligne">'
        '<span class="nom"></span><span></span>'
        f'<div class="frise axe">{graduations}<span class="curseur-heure"></span></div>'
        '<span></span><span></span><span></span><span></span><span></span>'
        '</div>'
    )


def html_entete():
    """Header row naming the columns on the right of the chart."""
    return (
        '<div class="ligne entete">'
        '<span class="nom"></span><span></span><span></span>'
        '<span class="titre-col duree">Dormi</span>'
        '<span class="titre-col centre">Cumul</span>'
        '<span class="titre-col">Efficacité</span>'
        '<span class="titre-col">Qualité</span><span class="titre-col">Forme</span>'
        '</div>'
    )


def html_legende(phrase):
    entrees = [(C_LIT, "carre", "Eveil"), (C_SOMMEIL, "carre", "Sommeil")]
    entrees += [(couleur, forme, libelle) for _, couleur, forme, libelle in REPERES]
    items = "".join(
        f'<span class="item"><i class="pastille {forme}" style="background:{couleur}"></i>{escape(texte)}</span>'
        for couleur, forme, texte in entrees
    )
    return f'<div class="legende">{items}<span class="phrase">{escape(phrase)}</span></div>'


CSS = f"""
  :root {{ color-scheme: dark; }}
  body {{ margin: 0; padding: 16px; background: {C_FOND}; color: {C_TEXTE};
         font-family: system-ui, sans-serif; font-size: 12px; }}
  .graphique {{ max-width: 1400px; margin: 0 auto; overflow-x: auto; }}
  .contenu {{ min-width: 760px; }}
  .legende {{ display: flex; flex-wrap: wrap; align-items: center; gap: 6px 18px;
             padding: 0 0 14px 150px; font-size: 11px; }}
  .item {{ display: inline-flex; align-items: center; gap: 6px; }}
  .pastille {{ display: inline-block; width: 11px; height: 11px; border-radius: 2px; }}
  .pastille.rond {{ border-radius: 50%; }}
  .phrase {{ margin-left: auto; color: {C_ROUGE}; font-size: 12px; }}
  .ligne {{ display: grid; grid-template-columns: 150px 98px minmax(0, 1fr) 64px 64px 64px 64px 64px;
           align-items: center; height: 26px; }}
  .nom {{ display: flex; justify-content: flex-end; padding-right: 12px; white-space: nowrap;
          font-variant-numeric: tabular-nums; }}
  .nom .jour {{ width: 26px; }}
  .nom .date {{ width: 34px; text-align: right; }}
  .nom .fleche {{ width: 20px; text-align: center; }}
  .marques {{ display: flex; width: 98px; height: 26px; }}
  .case {{ position: relative; width: 14px; height: 26px; flex: none; }}
  .case .marque {{ position: absolute; left: 50%; top: 50%; width: 11px; height: 11px;
                  border-radius: 2px; transform: translate(-50%, -50%); }}
  .case .marque.rond {{ border-radius: 50%; }}
  .frise {{ position: relative; height: 26px; overflow: hidden; }}
  .frise.axe {{ overflow: visible; height: 22px; }}
  .grille {{ position: absolute; top: 0; bottom: 0; border-left: 1px dotted #4d4d4d; }}
  .barre {{ position: absolute; top: 6.5px; height: 13px; border-radius: 7px; z-index: 1; }}
  .tick {{ position: absolute; top: 4px; transform: translateX(-50%); font-size: 12px; }}
  .duree {{ padding-left: 8px; font-size: 11px; }}
  .cumul {{ text-align: center; color: {C_CUMUL}; font-size: 11px; }}
  .eff {{ text-align: right; font-size: 12px; }}
  .eff.bas {{ color: {C_ROUGE}; }}
  .jauge {{ display: flex; justify-content: flex-end; gap: 3px; }}
  .jauge i {{ width: 6px; height: 6px; border-radius: 50%; }}
  .ligne.entete {{ height: 16px; }}
  .titre-col {{ text-align: right; font-size: 11px; }}
  .titre-col.duree {{ text-align: left; }}
  .titre-col.centre {{ text-align: center; }}
  .nuit > summary {{ list-style: none; cursor: pointer; border-radius: 4px; }}
  .nuit > summary::-webkit-details-marker {{ display: none; }}
  .nuit > summary:hover {{ background: rgba(255, 255, 255, 0.05); }}
  .contenu.survol .ligne .frise:not(.axe)::after {{ content: ""; position: absolute; top: 0; bottom: 0;
          left: var(--curseur-x); border-left: 1px solid rgba(255, 255, 255, 0.55); z-index: 2;
          pointer-events: none; }}
  .curseur-heure {{ display: none; position: absolute; top: 2px; left: var(--curseur-x);
          transform: translateX(-50%); padding: 1px 6px; border-radius: 4px; z-index: 2;
          background: {C_TEXTE}; color: {C_FOND}; font-size: 12px; font-variant-numeric: tabular-nums; }}
  .contenu.survol .curseur-heure {{ display: block; }}
  .nuit .rapport {{ margin: 8px 0 14px; padding: 12px; background: #0b1220; border-radius: 10px; }}
"""


JS_CURSEUR = """
// Vertical cursor line across night rows, with the matching time shown on the axis.
(function () {
  const contenu = document.querySelector('.contenu');
  const heure = document.querySelector('.curseur-heure');
  document.addEventListener('mousemove', e => {
    const frise = e.target.closest('summary .frise');
    if (!frise) { contenu.classList.remove('survol'); return; }
    const r = frise.getBoundingClientRect();
    const f = Math.min(Math.max((e.clientX - r.left) / r.width, 0), 1);
    const minutes = Math.round(f * 12 * 60);  // axis spans 21h to 9h
    const h = (21 + Math.floor(minutes / 60)) % 24, m = minutes % 60;
    contenu.style.setProperty('--curseur-x', (f * 100) + '%');
    heure.textContent = h + 'h' + String(m).padStart(2, '0');
    contenu.classList.add('survol');
  });
  document.addEventListener('mouseleave', () => contenu.classList.remove('survol'));
})();
"""


JS_REPLI = """
// Keep the clicked night under the pointer when its report is folded:
// a bottom spacer stops the browser from clamping the scroll position,
// then shrinks as the user scrolls back up.
(function () {
  const espace = document.createElement('div');
  document.body.appendChild(espace);
  function ajuster() {
    const base = document.documentElement.scrollHeight - espace.offsetHeight;
    espace.style.height = Math.max(0, window.scrollY + window.innerHeight - base) + 'px';
  }
  document.addEventListener('click', e => {
    const summary = e.target.closest('details.nuit > summary');
    if (!summary || !summary.parentElement.open) return;
    const avant = summary.getBoundingClientRect().top;
    espace.style.height = (espace.offsetHeight + summary.parentElement.offsetHeight) + 'px';
    requestAnimationFrame(() => {
      window.scrollBy(0, summary.getBoundingClientRect().top - avant);
      ajuster();
    });
  }, true);
  window.addEventListener('scroll', ajuster, { passive: true });
})();
"""


def ecrire_html(nuits, fichier_html):
    # Import local : resume_nocturne importe ce module pour lire les donnees.
    from resume_nocturne import fragment_nuit, CSS_RAPPORT, JS_RAPPORT

    cumuls = cumul_hebdo(nuits)
    sous85 = 100.0 * sum(1 for nuit in nuits if nuit["eff"] < 85) / len(nuits)
    phrase = f"{sous85:.0f} % des nuits ont une efficacité de sommeil inférieure à 85 %"
    lignes = "".join(
        html_ligne(nuit, cumuls.get(nuit["date"]), fragment_nuit(nuit["date"])) for nuit in nuits
    )

    page = f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>Graphique du sommeil</title>
<style>{CSS}{CSS_RAPPORT}</style>
</head>
<body>
<div class="graphique">
<div class="contenu">
{html_legende(phrase)}
{html_entete()}
{lignes}
{html_axe()}
</div>
</div>
<script>{JS_RAPPORT}{JS_CURSEUR}{JS_REPLI}</script>
</body>
</html>
"""
    with open(fichier_html, "w", encoding="utf-8") as f:
        f.write(page)
    print(f"Page HTML enregistrée : {fichier_html}")


def main():
    nuits = lire_donnees(FICHIER_XLSX)
    if not nuits:
        raise SystemExit("Aucune nuit exploitable trouvée dans le fichier.")
    for nuit in nuits:
        print(f"{nuit['label']} {nuit['date']}  sommeil={format_duree(nuit['sommeil'])}  eff={nuit['eff']:.1f} %")
    ecrire_html(nuits, FICHIER_HTML)


if __name__ == "__main__":
    main()
