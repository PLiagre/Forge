using System;
using Forge.Interface;
using UnityEngine;

namespace Forge.Montagne
{
    // En bas à droite de la ville, là où la carte a ses modes : bâtir, voir le plan, descendre dans la rue ; à leur gauche, la ville où l'on est, et le retour à la carte.
    public sealed class BarreDeLaCite
    {
        public const string NOM = "Commandes de la ville", ICI = "Où l'on est", CARTE = "Revenir à la carte", BATIR = "Construire", PLAN = "Voir le plan", MARCHER = "Descendre dans la rue";
        const float COTE = 24, ECART = 8;

        public readonly RectTransform Cadre; readonly BoutonIcone ici, carte, batir, plan, marcher; readonly Action ouvrir; string ecrit; int etat = -1;

        // Chaque geste est donné par celui qui porte l'écran ; `ouvrir` : la page de la ville.
        public BarreDeLaCite(Transform toile, Action ouvrir, Action revenir, Action construire, Action regarder, Action descendre)
        {
            this.ouvrir = ouvrir; Cadre = Pieces.Ancrer(SocleInterface.Cadre(toile, NOM, 0, 0, 0, Pieces.BOUTON), Pieces.BAS_DROITE, LegendeDeCarte.BORD, LegendeDeCarte.BORD);
            BoutonIcone Poser(float largeur) => new BoutonIcone(Cadre, largeur, Pieces.BOUTON, COTE); ici = Poser(120); carte = Poser(120); batir = Poser(LegendeDeCarte.PAS - 2); plan = Poser(LegendeDeCarte.PAS - 2); marcher = Poser(LegendeDeCarte.PAS - 2);
            var retour = new Geste(CARTE, "ModesDeCarte/politique", revenir, "Quitte la ville pour la carte de l'Europe.", "C").Avec("Carte"); carte.Cadre.sizeDelta = new Vector2(BoutonIcone.Largeur(retour, COTE, carte.Libelle), Pieces.BOUTON); carte.Regler(retour);
            this.construire = construire; this.regarder = regarder; this.descendre = descendre; Afficher(null, false, false, false);
        }
        readonly Action construire, regarder, descendre;

        // À chaque image : le nom de la ville, et ce qui est en main.
        public void Afficher(string ville, bool bati, bool vu, bool marche)
        {
            int neuf = (bati ? 1 : 0) + (vu ? 2 : 0) + (marche ? 4 : 0); if (neuf == etat && ville == ecrit) return; etat = neuf; ecrit = ville; ici.Montrer(ville != null);
            if (ville != null) { var geste = new Geste(ICI, SignesDeLaVille.VILLE, ouvrir, new Bulle(ville, "Ses habitants, ses ouvrages, ses réserves.", "1")).Avec(ville); ici.Cadre.sizeDelta = new Vector2(BoutonIcone.Largeur(geste, COTE, ici.Libelle), Pieces.BOUTON); ici.Regler(geste); }
            batir.Regler(new Geste(BATIR, "Cabinet/construire", construire, "Montre les parcelles libres et le sol que la pente refuse.", "B").Tenu(bati)); plan.Regler(new Geste(PLAN, "Cabinet/plan", regarder, "L'eau, la foule, la fièvre, le feu et les chemins, maison par maison.", "V").Tenu(vu));
            marcher.Regler(new Geste(MARCHER, "Cabinet/pas", descendre, marche ? "Remonte au-dessus des toits." : "Marche dans la ville. Maj presse le pas.", "Tab").Tenu(marche));
            float x = 0; foreach (var b in new[] { ici, carte, batir, plan, marcher }) { if (!b.Cadre.gameObject.activeSelf) continue; b.Placer(x, 0); x += b.Cadre.sizeDelta.x + (b == carte ? ECART : 2); } Cadre.sizeDelta = new Vector2(x - 2, Pieces.BOUTON);
        }
    }
}
