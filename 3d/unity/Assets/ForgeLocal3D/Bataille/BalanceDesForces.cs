using System;
using Forge.Interface;
using Forge.Pont;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Bataille
{
    // Une jauge plate : son rail, et ce qui en est plein. `aDroite` : elle se vide de gauche à droite.
    sealed class JaugeDeBataille
    {
        public readonly RectTransform Cadre; readonly RectTransform plein; readonly Image teinte; readonly float bord; float part = -1; Color couleur;
        public JaugeDeBataille(Transform parent, string nom, float x, float y, float largeur, float hauteur, bool aDroite = false, float bord = 1)
        {
            this.bord = bord; Cadre = SocleInterface.Cadre(parent, nom, x, y, largeur, hauteur); Pieces.Habiller(Cadre, Plaque.Rail); plein = SocleInterface.Cadre(Cadre, "Plein", bord, bord, 0, hauteur - 2 * bord); teinte = plein.gameObject.AddComponent<Image>(); teinte.raycastTarget = false;
            if (aDroite) { plein.anchorMin = plein.anchorMax = plein.pivot = Vector2.one; plein.anchoredPosition = new Vector2(-bord, -bord); }
        }
        public void Montrer(float neuve, Color c)
        {
            neuve = Mathf.Clamp01(neuve); if (c != couleur) { couleur = c; teinte.color = c; } if (Mathf.Abs(neuve - part) < 0.002f && (neuve > 0) == (part > 0)) return; part = neuve; plein.sizeDelta = new Vector2((Cadre.sizeDelta.x - 2 * bord) * part, plein.sizeDelta.y);
        }
        public void Elargir(float largeur) { Cadre.sizeDelta = new Vector2(largeur, Cadre.sizeDelta.y); float p = part; part = -1; Montrer(p, couleur); }
    }

    // Ce que l'écran sait d'un camp : son nom, ses armes, sa couleur, et ce que le monde y compte à cet instant.
    public sealed class CampMontre { public string Nom; public Texture2D Ecu; public Color Couleur; public int Hommes, AuDepart, Morts, Blesses, Fuyards; public int Tombes => Morts + Blesses; }

    // Le rapport des forces, en haut du champ : de part et d'autre, les armes, le nom, les hommes que le monde compte encore à chaque camp et ceux qu'il a perdus ; entre les deux, ce que chacun
    // pèse ; dessous, ce qu'il reste de jour.
    public sealed class BalanceDesForces
    {
        public const string NOM = "Rapport des forces"; public const float LARGEUR = 700, HAUTEUR = 66; const float BARRE = 220, ECU = 34;
        sealed class Cote { public RawImage ecu; public Text nom, hommes, pertes; public Infobulle bulle; public int dits = -1, tombes = -1; }

        public readonly RectTransform Cadre; readonly Cote[] cotes = new Cote[2]; readonly RectTransform gauche, droite, signe; readonly Image couleurGauche, couleurDroite; readonly Text jour; readonly RawImage astre; float part = -1; string dit; CampMontre[] camps;

        // `assaut` : on se bat pour une place.
        public BalanceDesForces(Transform toile, bool assaut = false)
        {
            Cadre = Pieces.Panneau(toile, NOM, Pieces.HAUT_MILIEU, 0, 0, LARGEUR, HAUTEUR, Plaque.Entete); for (int k = 0; k < 2; k++) cotes[k] = Poser(k == 1);
            float x = (LARGEUR - BARRE) / 2; var barre = SocleInterface.Cadre(Cadre, "Ce que chacun pèse", x, 20, BARRE, 12); Pieces.Habiller(barre, Plaque.Rail); gauche = SocleInterface.Cadre(barre, "À gauche", 1, 1, 0, 10); couleurGauche = gauche.gameObject.AddComponent<Image>(); droite = SocleInterface.Cadre(barre, "À droite", 0, 0, 0, 10); droite.anchorMin = droite.anchorMax = droite.pivot = Vector2.one; droite.anchoredPosition = new Vector2(-1, -1); couleurDroite = droite.gameObject.AddComponent<Image>(); couleurGauche.raycastTarget = couleurDroite.raycastTarget = false;
            var epees = SocleInterface.Icone(barre, "Bataille/melee", 0, 0, 28); signe = epees.rectTransform; signe.pivot = new Vector2(.5f, .5f); signe.anchorMin = signe.anchorMax = new Vector2(0, .5f);
            var temps = SocleInterface.Cadre(Cadre, "Jour qui reste", x, 38, BARRE, 22); var surface = temps.gameObject.AddComponent<Image>(); surface.color = Color.clear; astre = SocleInterface.Icone(temps, "Bataille/nuit", BARRE / 2 - 36, 3, 16); jour = Pieces.Ecrire(temps, "Heures", "", BARRE / 2 - 14, 0, 80, 22, Pieces.CORPS, Ton.Sourd); temps.gameObject.AddComponent<Infobulle>().contenu = new Bulle("La nuit", assaut ? "Elle sauve ceux qui défendent encore leurs murs." : "Elle sépare les armées : l'emporte qui a gardé la plus grande part des siens.");
        }

        Cote Poser(bool aDroite)
        {
            var c = new Cote(); var bloc = SocleInterface.Cadre(Cadre, aDroite ? "Camp de droite" : "Camp de gauche", aDroite ? LARGEUR - 232 : 6, 4, 226, HAUTEUR - 8); var surface = bloc.gameObject.AddComponent<Image>(); surface.color = Color.clear; c.bulle = bloc.gameObject.AddComponent<Infobulle>();
            var ecu = SocleInterface.Cadre(bloc, "Écu", aDroite ? 226 - ECU - 6 : 6, (HAUTEUR - 8 - ECU * Blasons.PROPORTION) / 2, ECU, ECU * Blasons.PROPORTION); c.ecu = ecu.gameObject.AddComponent<RawImage>(); c.ecu.raycastTarget = false; float x = aDroite ? 0 : ECU + 16, large = 226 - ECU - 16; var place = aDroite ? TextAnchor.MiddleRight : TextAnchor.MiddleLeft;
            c.nom = Pieces.Ecrire(bloc, "Nom", "", x, 4, large, 20, Pieces.CORPS, Ton.Titre, place); c.hommes = Pieces.Ecrire(bloc, "Hommes", "", aDroite ? x + 90 : x, 25, large - 90, 28, Pieces.GRAND, Ton.Titre, place, true); SocleInterface.Icone(bloc, "Grandeurs/tombe", aDroite ? x + 66 : x + large - 84, 31, 16); c.pertes = Pieces.Ecrire(bloc, "Pertes", "", aDroite ? x : x + large - 64, 25, 62, 28, Pieces.CORPS, Ton.Sourd, place); return c;
        }

        public void Poser(CampMontre gaucheVu, CampMontre droiteVu)
        {
            camps = new[] { gaucheVu, droiteVu }; for (int k = 0; k < 2; k++) { var c = cotes[k]; var camp = camps[k]; c.ecu.texture = camp.Ecu; Pieces.Couper(c.nom, camp.Nom, c.nom.rectTransform.sizeDelta.x); c.bulle.lire = () => Dire(camp); c.dits = c.tombes = -1; } couleurGauche.color = gaucheVu.Couleur; couleurDroite.color = droiteVu.Couleur; part = -1;
        }
        static Bulle Dire(CampMontre c) => new Bulle(c.Nom).Ligne("Debout", TexteDuMonde.Nombre(c.Hommes) + " sur " + TexteDuMonde.Nombre(c.AuDepart)).Ligne("Morts", TexteDuMonde.Nombre(c.Morts)).Ligne("Blessés", TexteDuMonde.Nombre(c.Blesses)).Ligne("Fuyards", TexteDuMonde.Nombre(c.Fuyards));

        // `reste` : les secondes de bataille avant la nuit.
        public void Afficher(double reste, bool pause)
        {
            if (camps == null) return; for (int k = 0; k < 2; k++) { var c = cotes[k]; var v = camps[k]; if (c.dits != v.Hommes) { c.dits = v.Hommes; c.hommes.text = TexteDuMonde.Nombre(v.Hommes); } if (c.tombes != v.Tombes) { c.tombes = v.Tombes; c.pertes.text = TexteDuMonde.Nombre(v.Tombes); } }
            float total = camps[0].Hommes + camps[1].Hommes, neuve = total > 0 ? camps[0].Hommes / total : 0.5f; if (Mathf.Abs(neuve - part) > 0.001f) { part = part < 0 ? neuve : Mathf.MoveTowards(part, neuve, 0.02f); float large = BARRE - 2; gauche.sizeDelta = new Vector2(large * part, 10); droite.sizeDelta = new Vector2(large * (1 - part), 10); signe.anchoredPosition = new Vector2(1 + large * part, 0); }
            string neuf = pause ? "En pause" : MotsDeBataille.Duree(reste); if (neuf != dit) { dit = neuf; jour.text = neuf; jour.color = Pieces.Couleur(pause ? Ton.Attention : reste < 900 ? Ton.Attention : Ton.Sourd); astre.enabled = !pause; jour.alignment = pause ? TextAnchor.MiddleCenter : TextAnchor.MiddleLeft; jour.rectTransform.anchoredPosition = new Vector2(pause ? BARRE / 2 - 40 : BARRE / 2 - 14, 0); }
        }
    }
}
