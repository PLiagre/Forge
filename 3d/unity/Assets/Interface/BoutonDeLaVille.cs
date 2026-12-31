using System;
using Forge.Pont;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface
{
    // En bas à droite de la carte, le bouton de la ville : il porte son nom, et ouvre la capitale du joueur bâtie en 3D. Il paraît quand la maison du joueur est servie.
    // Éteint, son infobulle dit ce que le monde répond : la ville n'est pas bâtie, ou son siège n'est pas sur la carte. Perdue, la capitale s'ouvre encore : le joueur
    // y retrouve ses murs percés, et l'infobulle dit à qui elle est. La province de la capitale et la touche V passent par le même geste.
    public sealed class BoutonDeLaVille
    {
        public const string NOM = "Entrer dans la ville", TOUCHE = "V", LECTURE = "Lecture de votre capitale…", HORS_CARTE = "Le siège de votre capitale n'est pas sur la carte.", DESCENTE = "La ville s'ouvre…", PERDUE = "Votre capitale est perdue.";
        const float ECART = 8, COTE = 24; const string TENUE = "Tenue par";

        readonly BoutonIcone bouton; readonly Func<LecturePartie> partie; readonly Func<string, long, bool> entrer; readonly Func<long, string> tenant; bool maisonVue, descendu; (string, float) ecrit;

        public Button Bouton => bouton.Clic; public string Phrase => bouton.Bulle.Phrase;
        // Le bouton répond au clic : la ville s'ouvre, et la descente n'est pas déjà partie.
        public bool Actif => bouton.Clic.interactable;

        // `entrer` reçoit le nom de la scène et la cellule du siège, et dit si la descente part ; `tenant` nomme celui qui tient cette terre quand ce n'est pas le joueur.
        public BoutonDeLaVille(Transform toile, Func<LecturePartie> partie, Func<string, long, bool> entrer, Func<long, string> tenant = null)
        {
            this.partie = partie; this.entrer = entrer; this.tenant = tenant; bouton = new BoutonIcone(toile, 120, Pieces.BOUTON, COTE); Pieces.Ancrer(bouton.Cadre, Pieces.BAS_DROITE, LegendeDeCarte.BORD + LegendeDeCarte.LARGEUR_DE_LA_BANDE + ECART, LegendeDeCarte.BORD); Regler(); bouton.Montrer(false);
        }

        // La descente par le passage à la capitale posé sur la carte ; sans passage, rien ne part.
        public static Func<string, long, bool> Par(GameObject carte) => (scene, cellule) => { var passage = carte.GetComponent<PassageALaCapitale>(); return passage != null && passage.Entrer(scene, cellule); };

        // La descente est-elle partie, par ce bouton ou d'un double-clic sur le siège ?
        public static Func<bool> Descente(GameObject carte) { PassageALaCapitale passage = null; return () => { if (passage == null) passage = carte.GetComponent<PassageALaCapitale>(); return passage != null && passage.SceneDemandee != null; }; }

        // Pourquoi la ville ne s'ouvre pas ; nul : elle s'ouvre.
        public string Refus
        {
            get
            {
                if (Perdue is MaisonLue perdue) return !TerresAvecKit.Scenes.ContainsKey(perdue.Id) ? PERDUE : perdue.Siege.CellId == null ? HORS_CARTE : descendu ? DESCENTE : null;
                var fiche = partie()?.Jouable; if (fiche == null) return LECTURE; if (!fiche.Ville.Batie || fiche.Ville.NomDeScene == null) return fiche.Ville.Raison == null ? LECTURE : AccueilDuPays.PhraseDeRaison(fiche.Ville.Raison);
                return fiche.Siege.CellId == null ? HORS_CARTE : descendu ? DESCENTE : null;
            }
        }

        // La maison du joueur quand elle n'a plus un lieu à elle : on ne la prendrait plus, et sa fiche ne dit plus où elle siège. Nulle sinon, et tant que tout n'est pas lu.
        MaisonLue Perdue
        {
            get { var p = partie(); return p?.Jouables != null && p.Jouables.Presente && p.Jouable == null && p.Monde != null && p.Monde.Presente && p.Maison != null && p.Maison.Presente && p.Maison.Donnees.Id == p.Monde.Donnees.MaisonDuJoueur ? p.Maison.Donnees : null; }
        }

        // À chaque image.
        public void Afficher()
        {
            var monde = partie()?.Monde; if (monde != null && monde.Presente && monde.Donnees.MaisonDuJoueur != null) maisonVue = true; bouton.Montrer(maisonVue); if (maisonVue) Regler();
        }

        void Regler()
        {
            var perdue = Perdue; string siege = perdue != null ? perdue.Siege.Nom : partie()?.Jouable?.Siege.Nom, refus = Refus, autre = perdue?.Siege.CellId is long ici ? tenant?.Invoke(ici) : null; var cle = (siege + "|" + refus + "|" + (perdue == null ? null : "perdue " + autre), bouton.Cadre.lossyScale.x); if (cle == ecrit) return; ecrit = cle; // un texte se mesure à l'échelle de l'écran
            string libelle = siege == null ? "Votre ville" : refus != null ? siege : (perdue != null ? "Voir " : "Entrer à ") + siege; var bulle = new Bulle(NOM, siege == null ? null : perdue != null ? siege + " est perdue." : siege + ", votre capitale.", TOUCHE); if (autre != null) bulle.Ligne(TENUE, autre);
            var geste = new Geste(NOM, "Cabinet/ville", Entrer, bulle).Avec(libelle).Si(refus); bouton.Cadre.sizeDelta = new Vector2(BoutonIcone.Largeur(geste, COTE, bouton.Libelle), Pieces.BOUTON); bouton.Regler(geste);
        }

        // Une seule descente : la carte se ferme derrière elle.
        public void Entrer() { if (Refus != null) return; var perdue = Perdue; var fiche = partie().Jouable; if (perdue != null ? entrer(TerresAvecKit.Scenes[perdue.Id], perdue.Siege.CellId.Value) : entrer(fiche.Ville.NomDeScene, fiche.Siege.CellId.Value)) { descendu = true; Regler(); } }
    }
}
