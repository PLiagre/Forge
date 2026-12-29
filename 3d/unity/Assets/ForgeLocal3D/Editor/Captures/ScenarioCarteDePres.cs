using System;
using System.Collections;
using Forge.Interface;
using Forge.Pont;
using UnityEngine;

namespace ForgeLocal3D.Captures
{
    // La carte de près, branchée au vrai service, en 1920 × 1080, la Savoie jouée un jour d'été : 01 à 04 le pays de Chambéry à quatre hauteurs, de la terre
    // aux royaumes ; 05 la plaine du Pô. Chaque image échoue si un texte sort de sa boîte ou si une commande est muette.
    static class ScenarioCarteDePres
    {
        const string GROUPE = "carte-de-pres"; const int LARGEUR = ScenarioAccueil.LARGEUR, HAUTEUR = ScenarioAccueil.HAUTEUR, UN_JOUR_D_ETE = 195; const long MILAN = 10466;

        [ScenarioDeCapture(GROUPE, "01-de-pres", Largeur = LARGEUR, Hauteur = HAUTEUR, Ticks = UN_JOUR_D_ETE)]
        static IEnumerator DePres(Camera camera)
        {
            for (var o = ScenarioAccueil.OuvrirLaCarte(); o.MoveNext();) yield return o.Current;
            var (_, cabinet, _) = ScenarioAccueil.Lire(); var accueil = cabinet.Accueil;
            for (var a = AttentesDeCapture.Jusqua(() => accueil.Montree != null && accueil.Commencer.interactable && accueil.TexteDeLaFiche.EndsWith(ScenarioAccueil.VILLE_BATIE, StringComparison.Ordinal), () => "aucun départ pris d'avance : « " + accueil.TexteDuNom + " »"); a.MoveNext();) yield return null;
            for (var c = ScenarioAccueil.Commencer(cabinet); c.MoveNext();) yield return c.Current;
            for (var a = AttentesDeCapture.Jusqua(() => ScenarioInterface.Etat().Siege != null && ScenarioInterface.Etat().Registre != null, () => "le pays pris n'est pas lu"); a.MoveNext();) yield return null; for (var v = Vue(Siege(), 0, 60); v.MoveNext();) yield return v.Current;
        }
        [ScenarioDeCapture(GROUPE, "02-la-province", Largeur = LARGEUR, Hauteur = HAUTEUR)] static IEnumerator LaProvince(Camera c) => Vue(Siege(), 0, 110);
        [ScenarioDeCapture(GROUPE, "03-les-pays", Largeur = LARGEUR, Hauteur = HAUTEUR)] static IEnumerator LesPays(Camera c) => Vue(Siege(), 0, 220);
        [ScenarioDeCapture(GROUPE, "04-les-royaumes", Largeur = LARGEUR, Hauteur = HAUTEUR)] static IEnumerator LesRoyaumes(Camera c) => Vue(Siege(), 0, 700);

        [ScenarioDeCapture(GROUPE, "05-la-plaine", Largeur = LARGEUR, Hauteur = HAUTEUR)] static IEnumerator LaPlaine(Camera c) => Vue(MILAN, 0, 75);

        // --- Les gestes ----------------------------------------------------------------------------------------------------------------------------

        static long Siege() => ScenarioInterface.Etat().Siege ?? throw ScenarioInterface.Faux("le siège du pays n'est pas servi");
        // La vue menée au-dessus d'un lieu, au milieu de ce que l'interface laisse libre.
        static void Cadrer(long cellule, long rang, float demi)
        {
            var (carte, _, guerre) = ScenarioAccueil.Lire(); var bourg = carte.BourgDuLieu(cellule, rang) ?? throw ScenarioInterface.Faux("la carte ne place pas le lieu " + rang + " de la terre " + cellule); ScenarioAccueil.Viser(carte, guerre, bourg.place, demi);
        }
        static IEnumerator Vue(long cellule, long rang, float demi)
        {
            var (_, cabinet, _) = ScenarioAccueil.Lire(); if (cabinet.Volet.Montree != null) cabinet.Volet.Fermer(); yield return null; Cadrer(cellule, rang, demi); yield return null; for (var f = ScenarioInterface.Finir("la terre " + cellule + " à " + demi + " km"); f.MoveNext();) yield return f.Current;
        }
    }
}
