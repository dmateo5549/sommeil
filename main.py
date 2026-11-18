# -*- coding: utf-8 -*-
"""
Graphique des nuits (temps au lit / sommeil / efficacité) depuis un fichier XLSX.
Dependances : pip install pandas matplotlib openpyxl
Usage       : python graphique_sommeil.py [chemin_du_fichier.xlsx]
Sortie      : graphique_sommeil.png
"""

import datetime as dt
import sys

import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Patch

FICHIER_XLSX = sys.argv[1] if len(sys.argv) > 1 else "data.xlsx"
FICHIER_PNG = "graphique_sommeil.png"

C_FOND = "#151515"
C_TEXTE = "#c3c2b7"
C_LIT = "#1a2e45"
C_SOMMEIL = "#2a78d6"
C_ROUGE = "#ec7e7e"
C_NAGE = "#38bdf8"

JOURS = ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"]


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
            "label": f"{JOURS[date.weekday()]} {date.day}",
            "weekend": date.weekday() >= 5,
            "nage": nage,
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


def tracer(nuits, fichier_png):
    n = len(nuits)
    fig, ax = plt.subplots(figsize=(14.7, 7.7), dpi=100)
    fig.patch.set_facecolor(C_FOND)
    ax.set_facecolor(C_FOND)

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
        couleur_eff = C_TEXTE if nuit["eff"] >= 85 else C_ROUGE
        ax.text(12.3, y, format_duree(nuit["sommeil"]), color=C_TEXTE,
                va="center", ha="left", fontsize=11, clip_on=False)
        ax.text(13.6, y, f"{nuit['eff']:.0f} %", color=couleur_eff,
                va="center", ha="right", fontsize=12, clip_on=False)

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
        Patch(facecolor=C_LIT, label="Temps au lit"),
        Patch(facecolor=C_SOMMEIL, label="Sommeil"),
        Patch(facecolor=C_TEXTE, label="Nuit de week-end"),
        Patch(facecolor=C_NAGE, label="Natation la veille"),
    ]
    ax.legend(handles=handles, loc="lower left", bbox_to_anchor=(0.0, 1.02),
              ncol=4, frameon=False, labelcolor=C_TEXTE,
              handlelength=1.1, handleheight=1.1, columnspacing=2.0, fontsize=11)

    fig.subplots_adjust(left=0.07, right=0.88, top=0.87, bottom=0.09)

    sous85 = 100.0 * sum(1 for nuit in nuits if nuit["eff"] < 85) / n
    phrase = f"{sous85:.0f} % des nuits ont une efficacité de sommeil inférieure à 85 %"

    fig.canvas.draw()
    bb = ax.get_legend().get_window_extent()
    y_leg = ax.transAxes.inverted().transform((0, (bb.y0 + bb.y1) / 2))[1]
    ax.text(1.0, y_leg, phrase, transform=ax.transAxes,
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
