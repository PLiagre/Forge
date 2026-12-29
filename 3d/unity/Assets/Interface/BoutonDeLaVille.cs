using System;
using Forge.Pont;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface
{
    // En bas à droite de la carte, le bouton de la ville : il porte son nom, et ouvre la capitale du joueur bâtie en 3D. Il paraît quand la maison du joueur est servie.
    // Éteint, son infobulle dit ce que le monde répond : la ville n'est pas bâtie, ou son siège n'est pas sur la carte. La province de la capitale et la touche V
    // passent par le même geste.
    public sealed class BoutonDeLaVille
    {
        public const string NOM = "Entrer dans la ville", TOUCHE = "V", LECTURE = "Lecture de votre capitale…", HORS_CARTE = "Le siège de votre capitale n'est pas sur la carte.", DESCENTE = "La ville s'ouvre…";
        const float ECART = 8, COTE = 24;

        readonly BoutonIcone bouton; readonly Func<LecturePartie> partie; readonly Func<string, long, bool> entrer; bool maisonVue, descendu; (string, float) ecrit;

        public Button Bouton => bouton.Clic; public string Phrase => bouton.Bulle.Phrase;
        // Le bouton répond au clic : la ville s'ouvre, et la descente n'est pas déjà partie.
        public bool Actif => bouton.Clic.interactable;

        // `entrer` reçoit le nom de la scène et la cellule du siège, et dit si la descente part.
        public BoutonDeLaVille(Transform toile, Func<LecturePartie> partie, Func<string, long, bool> entrer)
        {
            this.partie = partie; this.entrer = entrer; bouton = new BoutonIcone(toile, 120, Pieces.BOUTON, COTE); Pieces.Ancrer(bouton.Cadre, Pieces.BAS_DROITE, LegendeDeCarte.BORD + LegendeDeCarte.LARGEUR_DE_LA_BANDE + ECART, LegendeDeCarte.BORD); Regler(); bouton.Montrer(false);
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
                var fiche = partie()?.Jouable; if (fiche == null) return LECTURE; if (!fiche.Ville.Batie || fiche.Ville.NomDeScene == null) return fiche.Ville.Raison == null ? LECTURE : AccueilDuPays.PhraseDeRaison(fiche.Ville.Raison);
                return fiche.Siege.CellId == null ? HORS_CARTE : descendu ? DESCENTE : null;
            }
        }

        // À chaque image.
        public void Afficher()
        {
            var monde = partie()?.Monde; if (monde != null && monde.Presente && monde.Donnees.MaisonDuJoueur != null) maisonVue = true; bouton.Montrer(maisonVue); if (maisonVue) Regler();
        }

        void Regler()
        {
            string siege = partie()?.Jouable?.Siege.Nom, refus = Refus; var cle = (siege + "|" + refus, bouton.Cadre.lossyScale.x); if (cle == ecrit) return; ecrit = cle; // un texte se mesure à l'échelle de l'écran
            string libelle = siege == null ? "Votre ville" : refus == null ? "Entrer à " + siege : siege;
            var geste = new Geste(NOM, "Cabinet/ville", Entrer, new Bulle(NOM, siege == null ? null : siege + ", votre capitale.", TOUCHE)).Avec(libelle).Si(refus); bouton.Cadre.sizeDelta = new Vector2(BoutonIcone.Largeur(geste, COTE, bouton.Libelle), Pieces.BOUTON); bouton.Regler(geste);
        }

        // Une seule descente : la carte se ferme derrière elle.
        public void Entrer() { if (Refus != null) return; var fiche = partie().Jouable; if (entrer(fiche.Ville.NomDeScene, fiche.Siege.CellId.Value)) { descendu = true; Regler(); } }
    }
}
