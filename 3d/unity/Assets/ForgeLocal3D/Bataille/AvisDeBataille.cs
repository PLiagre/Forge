using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Interface;
using Forge.Pont;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Bataille
{
    // Ce qui vient d'arriver, à gauche du champ : une ligne par fait, qui s'efface d'elle-même. Un clic y mène la caméra.
    public sealed class AvisDeBataille
    {
        public const string NOM = "Avis", VOIR = "Voir l'endroit"; const int AU_PLUS = 7; const float HAUTEUR = 32, ENTRE = 4, DUREE = 9, PALIT = 1.2f, LARGE = 330, PRESQUE = 12; // en secondes réelles ; en secondes de bataille, l'écart sous lequel deux faits pareils n'en font qu'un
        sealed class Ligne { public RectTransform cadre; public CanvasGroup voile; public RawImage icone; public Text texte; public Image trait; public float age; public Vector2 place; public string dit; public int fois; public double quand; public Color teinte; }

        readonly RectTransform cadre; readonly Action<Vector2> mener; readonly List<Ligne> lignes = new List<Ligne>(); readonly Stack<Ligne> libres = new Stack<Ligne>(); public IEnumerable<string> Dits => lignes.Select(l => l.texte.text);

        public AvisDeBataille(Transform toile, Action<Vector2> mener) { this.mener = mener; cadre = Pieces.Ancrer(SocleInterface.Cadre(toile, NOM, 0, 0, LARGE, 10), Pieces.HAUT_GAUCHE, 10, 10); }

        // `ou` : l'endroit du champ que le clic montrera ; `quand` : l'instant de la bataille.
        public void Dire(string dit, string icone, Ton ton, Vector2 ou, double quand)
        {
            // Trois troupes qui rompent ensemble font une ligne, et son compte.
            var pareille = lignes.FirstOrDefault(l => l.dit == dit && Math.Abs(l.quand - quand) < PRESQUE); if (pareille != null) { pareille.fois++; pareille.age = Mathf.Min(pareille.age, PALIT); pareille.texte.text = dit + "  × " + pareille.fois; Placer(pareille, ou); return; }
            if (lignes.Count >= AU_PLUS) Rendre(lignes[lignes.Count - 1]); var une = libres.Count > 0 ? libres.Pop() : Coudre(); une.cadre.gameObject.SetActive(true); une.dit = dit; une.fois = 1; une.quand = quand; une.age = 0; une.texte.text = dit; une.icone.texture = SocleInterface.Planche(icone); une.trait.color = Pieces.Couleur(ton); Placer(une, ou); lignes.Insert(0, une); Ranger();
        }
        static void Placer(Ligne l, Vector2 ou) => l.place = ou;

        Ligne Coudre()
        {
            var l = new Ligne(); l.cadre = SocleInterface.Cadre(cadre, "Avis", 0, 0, LARGE, HAUTEUR); Pieces.Habiller(l.cadre, Plaque.Infobulle, true); l.voile = l.cadre.gameObject.AddComponent<CanvasGroup>(); l.trait = SocleInterface.Cadre(l.cadre, "Ton", 2, 2, 4, HAUTEUR - 4).gameObject.AddComponent<Image>(); l.trait.raycastTarget = false; l.icone = SocleInterface.Icone(l.cadre, "Bataille/melee", 13, 5, 22); l.texte = Pieces.Ecrire(l.cadre, "Texte", "", 44, 0, LARGE - 52, HAUTEUR);
            var b = l.cadre.gameObject.AddComponent<Button>(); b.transition = Selectable.Transition.None; b.navigation = new Navigation { mode = Navigation.Mode.None }; b.onClick.AddListener(() => mener(l.place)); l.cadre.gameObject.AddComponent<Infobulle>().contenu = new Bulle(VOIR, null, "Clic"); return l;
        }
        void Rendre(Ligne l) { lignes.Remove(l); l.cadre.gameObject.SetActive(false); libres.Push(l); }
        void Ranger() { for (int i = 0; i < lignes.Count; i++) lignes[i].cadre.anchoredPosition = new Vector2(0, -i * (HAUTEUR + ENTRE)); }

        // `duree` : ce qui vient de passer, nul en pause ; les lignes n'y vieillissent pas.
        public void Vieillir(float duree)
        {
            bool partie = false; for (int i = lignes.Count - 1; i >= 0; i--) { var l = lignes[i]; l.age += duree; l.voile.alpha = Mathf.Clamp01((DUREE - l.age) / PALIT) * Mathf.Clamp01(0.25f + l.age * 4); if (l.age > DUREE) { Rendre(l); partie = true; } } if (partie) Ranger();
        }
    }

    // La fin : qui l'emporte et comment, ce que chaque camp y a laissé, et le retour à la carte.
    public sealed class FinDeBataille
    {
        public const string NOM = "Fin de la bataille", CARTE = "Revenir à la carte", REGARDER = "Regarder le champ"; const float LARGEUR = 520, COLONNE = 150; static readonly (string icone, string dit)[] LIGNES = { ("BarreDuPays/hommes", "Debout"), ("Grandeurs/tombe", "Morts"), ("Bataille/blesse", "Blessés"), ("Bataille/fuyard", "Fuyards") };
        public readonly RectTransform Cadre; readonly BoutonIcone[] choix;
        // L'écran a changé de taille : les libellés se mesurent de nouveau.
        public void Remesurer() { foreach (var b in choix) b.Regler(b.Geste); }

        public FinDeBataille(Transform toile, string titre, string icone, Ton ton, string dit, CampMontre gauche, CampMontre droite, Action carte, Action regarder)
        {
            const float TETE = 66; float hauteur = TETE + 72 + LIGNES.Length * 30 + 70; Cadre = Pieces.Panneau(toile, NOM, Pieces.CENTRE, 0, 0, LARGEUR, hauteur); var tete = SocleInterface.Cadre(Cadre, "En-tête", 1, 1, LARGEUR - 2, TETE); Pieces.Habiller(tete, Plaque.Entete); SocleInterface.Icone(tete, icone, 16, 9, 48); Pieces.Ecrire(tete, "Titre", titre, 78, 8, LARGEUR - 100, 28, 26, ton, serif: true); Pieces.Ecrire(tete, "Comment", dit, 78, 36, LARGEUR - 100, 22, Pieces.CORPS, Ton.Sourd);
            float y = TETE + 14, x0 = LARGEUR - 2 * COLONNE - 20; var camps = new[] { gauche, droite };
            for (int k = 0; k < 2; k++) { float x = x0 + k * COLONNE; var ecu = SocleInterface.Cadre(Cadre, "Écu", x + (COLONNE - 30) / 2, y, 30, 30 * Blasons.PROPORTION).gameObject.AddComponent<RawImage>(); ecu.texture = camps[k].Ecu; ecu.raycastTarget = false; var nom = Pieces.Ecrire(Cadre, "Camp", "", x + 4, y + 36, COLONNE - 8, 20, Pieces.CORPS, Ton.Titre, TextAnchor.MiddleCenter); Pieces.Couper(nom, camps[k].Nom, COLONNE - 8); } y += 62;
            for (int l = 0; l < LIGNES.Length; l++)
            {
                Pieces.Filet(Cadre, 16, y, LARGEUR - 32); SocleInterface.Icone(Cadre, LIGNES[l].icone, 20, y + 4, 22); Pieces.Ecrire(Cadre, LIGNES[l].dit, LIGNES[l].dit, 52, y, 130, 30); for (int k = 0; k < 2; k++) { var c = camps[k]; int n = l == 0 ? c.Hommes : l == 1 ? c.Morts : l == 2 ? c.Blesses : c.Fuyards; Pieces.Ecrire(Cadre, LIGNES[l].dit + ", " + c.Nom, TexteDuMonde.Nombre(n), x0 + k * COLONNE, y, COLONNE, 30, Pieces.VALEUR, Ton.Titre, TextAnchor.MiddleCenter, true); } y += 30;
            }
            const float LARGE = 220; choix = new[] { new BoutonIcone(Cadre, LARGE, 38, 24).Placer(LARGEUR / 2 - LARGE - 6, y + 18).Regler(new Geste(REGARDER, "Cabinet/oeil", regarder, "Ferme cette page et laisse le champ devant vous.").Avec(REGARDER)), new BoutonIcone(Cadre, LARGE, 38, 24).Placer(LARGEUR / 2 + 6, y + 18).Regler(new Geste(CARTE, "ModesDeCarte/politique", carte, "Le monde reprend, avec ceux qui restent.").Avec(CARTE).Tenu(true)) };
        }
        public bool Montree { get => Cadre.gameObject.activeSelf; set => Cadre.gameObject.SetActive(value); }
    }
}
