# -*- coding: utf-8 -*-
"""
Graphique des nuits (temps au lit / sommeil / efficacité) depuis un fichier XLSX.
Dependances : pip install pandas matplotlib openpyxl ephem
Usage       : python main.py [chemin_du_fichier.xlsx]
Sortie      : graphique_sommeil.png
"""

import datetime as dt
import sys

import ephem
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import FancyBboxPatch, Patch
from matplotlib.transforms import blended_transform_factory

FICHIER_XLSX = sys.argv[1] if len(sys.argv) > 1 else "data2.xlsx"
FICHIER_PNG = "graphique_sommeil.png"

C_FOND = "#151515"
C_TEXTE = "#c3c2b7"
C_LIT = "#1a2e45"
C_SOMMEIL = "#2a78d6"
C_ROUGE = "#ec7e7e"
C_NAGE = "#38bdf8"
C_LUNE = "#f5c542"
C_CUMUL = "#f472b6"

JOURS = ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"]
MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]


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

    nuits = []
    for _, row in df.iterrows():
        couche = parse_heure(row.get(c_couche))
        lever = parse_heure(row.get(c_lever))
        if couche is None or lever is None:
            continue
        date = parse_date(row[c_jour])
        if date is None:
            continue
        endo = parse_heure(row.get(c_endo)) or 0.0
        rev = parse_heure(row.get(c_rev))
        duree_rev = parse_heure(row.get(c_duree)) or 0.0
        v_sport = row.get(c_sport)
        nage = isinstance(v_sport, str) and "nage" in v_sport.lower()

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
            "label": f"{JOURS[date.weekday()]} {date.day} {MOIS[date.month - 1]}",
            "weekend": date.weekday() >= 5,
            "nage": nage,
            "pleine_lune": nuit_pleine_lune(date),
            "lit": (couche, lever),
            "segments": segments,
            "sommeil": sommeil,
            "eff": eff,
        })
    return nuits


def barre_arrondie(ax, x0, x1, y, hauteur, couleur):
    if x1 <= x0:
        return
    patch = FancyBboxPatch(
        (x0, y - hauteur / 2), x1 - x0, hauteur,
        boxstyle=f"round,pad=0,rounding_size={hauteur / 2}",
        facecolor=couleur, edgecolor="none",
    )
    ax.add_patch(patch)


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


def tracer(nuits, fichier_png):
    n = len(nuits)
    cumuls = cumul_hebdo(nuits)
    fig, ax = plt.subplots(figsize=(14.7, 7.7), dpi=100)
    fig.patch.set_facecolor(C_FOND)
    ax.set_facecolor(C_FOND)

    # x en fraction de la figure, y en donnees : colonnes de droite independantes de l'axe.
    colonnes = blended_transform_factory(fig.transFigure, ax.transData)
    hauteur = 0.5
    for i, nuit in enumerate(nuits):
        y = i
        lit0, lit1 = nuit["lit"]
        barre_arrondie(ax, h21(lit0), h21(lit1), y, hauteur, C_LIT)
        for s0, s1 in nuit["segments"]:
            barre_arrondie(ax, h21(s0), h21(s1), y, hauteur, C_SOMMEIL)
        if nuit["weekend"]:
            ax.plot([max(h21(lit0) - 0.18, 0.05)], [y], marker="s", markersize=8,
                    color=C_TEXTE, linestyle="none", zorder=5)
        if nuit["nage"]:
            ax.plot([max(h21(lit0) - 0.38, 0.05)], [y], marker="s", markersize=8,
                    color=C_NAGE, linestyle="none", zorder=5)
        if nuit["pleine_lune"]:
            ax.plot([max(h21(lit0) - 0.58, 0.05)], [y], marker="o", markersize=8,
                    color=C_LUNE, linestyle="none", zorder=5)
        couleur_eff = C_TEXTE if nuit["eff"] >= 85 else C_ROUGE
        ax.text(0.885, y, format_duree(nuit["sommeil"]), color=C_TEXTE, transform=colonnes,
                va="center", ha="left", fontsize=11, clip_on=False)
        ax.text(0.99, y, f"{nuit['eff']:.0f} %", color=couleur_eff, transform=colonnes,
                va="center", ha="right", fontsize=12, clip_on=False)
        if nuit["date"] in cumuls:
            ax.text(0.94, y, format_duree(cumuls[nuit["date"]]), color=C_CUMUL, transform=colonnes,
                    va="center", ha="center", fontsize=11, clip_on=False)

    ax.set_xlim(0, 12)
    ax.set_ylim(n - 0.5, -0.6)
    ax.set_xticks(range(0, 13, 2))
    ax.set_xticklabels(["21h", "23h", "1h", "3h", "5h", "7h", "9h"])
    ax.set_yticks(range(n))
    ax.set_yticklabels([nuit["label"] for nuit in nuits])
    ax.tick_params(colors=C_TEXTE, labelsize=11, length=0)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.set_axisbelow(True)
    ax.grid(axis="x", color="#4d4d4d", linestyle=":", linewidth=1.0)

    handles = [
        Patch(facecolor=C_LIT, label="Eveil"),
        Patch(facecolor=C_SOMMEIL, label="Sommeil"),
        Patch(facecolor=C_TEXTE, label="Week-End"),
        Patch(facecolor=C_NAGE, label="Natation la veille"),
        Line2D([], [], marker="o", markersize=8, color=C_LUNE, linestyle="none",
               label="Pleine lune"),
        Patch(facecolor=C_CUMUL, label="Cumul semaine"),
    ]
    ax.legend(handles=handles, loc="lower left", bbox_to_anchor=(0.0, 1.02),
              ncol=6, frameon=False, labelcolor=C_TEXTE,
              handlelength=1.1, handleheight=1.1, columnspacing=1.2, fontsize=11)

    fig.subplots_adjust(left=0.07, right=0.88, top=0.87, bottom=0.09)

    sous85 = 100.0 * sum(1 for nuit in nuits if nuit["eff"] < 85) / n
    phrase = f"{sous85:.0f} % des nuits ont une efficacité de sommeil inférieure à 85 %"

    fig.canvas.draw()
    bb = ax.get_legend().get_window_extent()
    y_leg = ax.transAxes.inverted().transform((0, (bb.y0 + bb.y1) / 2))[1]
    # Phrase calee sur le bord droit de la figure, a la hauteur de la legende.
    ax.text(0.99, y_leg, phrase, transform=blended_transform_factory(fig.transFigure, ax.transAxes),
            ha="right", va="center", color=C_ROUGE, fontsize=12)

    fig.savefig(fichier_png, facecolor=fig.get_facecolor())
    plt.close(fig)
    print(f"Graphique enregistré : {fichier_png}")


def main():
    nuits = lire_donnees(FICHIER_XLSX)
    if not nuits:
        raise SystemExit("Aucune nuit exploitable trouvée dans le fichier.")
    for nuit in nuits:
        print(f"{nuit['label']} {nuit['date']}  sommeil={format_duree(nuit['sommeil'])}  eff={nuit['eff']:.1f} %")
    tracer(nuits, FICHIER_PNG)


if __name__ == "__main__":
    main()
