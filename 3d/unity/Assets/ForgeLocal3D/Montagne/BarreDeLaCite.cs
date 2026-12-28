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

        public readonly RectTransform Cadre; readonly BoutonIcone ici, carte, batir, plan, marcher; readonly Action ouvrir, revenir, construire, regarder, descendre; (string, int, float) ecrit;

        // Chaque geste est donné par celui qui porte l'écran ; `ouvrir` : la page de la ville.
        public BarreDeLaCite(Transform toile, Action ouvrir, Action revenir, Action construire, Action regarder, Action descendre)
        {
            (this.ouvrir, this.revenir, this.construire, this.regarder, this.descendre) = (ouvrir, revenir, construire, regarder, descendre); Cadre = Pieces.Ancrer(SocleInterface.Cadre(toile, NOM, 0, 0, 0, Pieces.BOUTON), Pieces.BAS_DROITE, LegendeDeCarte.BORD, LegendeDeCarte.BORD);
            BoutonIcone Poser(float largeur) => new BoutonIcone(Cadre, largeur, Pieces.BOUTON, COTE); ici = Poser(120); carte = Poser(120); batir = Poser(LegendeDeCarte.PAS - 2); plan = Poser(LegendeDeCarte.PAS - 2); marcher = Poser(LegendeDeCarte.PAS - 2);
            Afficher(null, false, false, false);
        }

        // À chaque image : le nom de la ville, et ce qui est en main. Les libellés se mesurent à l'échelle de l'écran : quand elle change, la barre se refait.
        public void Afficher(string ville, bool bati, bool vu, bool marche)
        {
            var neuf = (ville, (bati ? 1 : 0) + (vu ? 2 : 0) + (marche ? 4 : 0), Cadre.lossyScale.x); if (neuf == ecrit) return; ecrit = neuf; ici.Montrer(ville != null);
            void Nommer(BoutonIcone bouton, Geste geste) { bouton.Cadre.sizeDelta = new Vector2(BoutonIcone.Largeur(geste, COTE, bouton.Libelle), Pieces.BOUTON); bouton.Regler(geste); }
            if (ville != null) Nommer(ici, new Geste(ICI, SignesDeLaVille.VILLE, ouvrir, new Bulle(ville, "Ses habitants, ses ouvrages, ses réserves.", "1")).Avec(ville)); Nommer(carte, new Geste(CARTE, "ModesDeCarte/politique", revenir, "Quitte la ville pour la carte de l'Europe.", "C").Avec("Carte"));
            batir.Regler(new Geste(BATIR, "Cabinet/construire", construire, "Montre les parcelles libres et le sol que la pente refuse.", "B").Tenu(bati)); plan.Regler(new Geste(PLAN, "Cabinet/plan", regarder, "L'eau, la foule, la fièvre, le feu et les chemins, maison par maison.", "V").Tenu(vu));
            marcher.Regler(new Geste(MARCHER, "Cabinet/pas", descendre, marche ? "Remonte au-dessus des toits." : "Marche dans la ville. Maj presse le pas.", "Tab").Tenu(marche));
            float x = 0; foreach (var b in new[] { ici, carte, batir, plan, marcher }) { if (!b.Cadre.gameObject.activeSelf) continue; b.Placer(x, 0); x += b.Cadre.sizeDelta.x + (b == carte ? ECART : 2); } Cadre.sizeDelta = new Vector2(x - 2, Pieces.BOUTON);
        }
    }
}
