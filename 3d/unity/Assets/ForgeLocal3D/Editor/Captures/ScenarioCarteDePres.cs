using System;
using System.Collections;
using System.Linq;
using Forge.Interface;
using Forge.Pont;
using UnityEngine;
using UnityEngine.UI;

namespace ForgeLocal3D.Captures
{
    // La carte de près et la fenêtre d'une province, branchées au vrai service, en 1920 × 1080, la Savoie jouée un jour d'été :
    //   01 à 04 le pays de Chambéry à quatre hauteurs, de la terre aux royaumes ; 05 la province de la capitale au volet ; 06 un de ses lieux survolé dans la page ;
    //   07 ce lieu choisi, que la carte entoure ; 08 un lieu choisi sur la carte, que la page allume ; 09 la province de Milan ; 10 la plaine du Pô.
    // Chaque image échoue si un texte sort de sa boîte, si une commande est muette ou si l'écran ne montre pas ce que le geste demande.
    static class ScenarioCarteDePres
    {
        const string GROUPE = "carte-de-pres"; const int LARGEUR = ScenarioAccueil.LARGEUR, HAUTEUR = ScenarioAccueil.HAUTEUR, UN_JOUR_D_ETE = 195; const long GRENOBLE = 1, SUR_LA_CARTE = 6, MILAN = 10466;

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

        [ScenarioDeCapture(GROUPE, "05-la-fenetre", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator LaFenetre(Camera camera)
        {
            Cadrer(Siege(), 0, 75); for (var o = Ouvrir(Siege()); o.MoveNext();) yield return o.Current; Tient();
            for (var f = ScenarioInterface.Finir("la province de la capitale"); f.MoveNext();) yield return f.Current;
        }

        [ScenarioDeCapture(GROUPE, "06-un-lieu-survole", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator UnLieuSurvole(Camera camera)
        {
            var (carte, cabinet, _) = ScenarioAccueil.Lire(); var grenoble = Carte(GRENOBLE); GestesDeCapture.Survoler(carte.camera, grenoble); yield return null; yield return null;
            if (!Equals(carte.LieuDesigne, (Siege(), GRENOBLE))) throw ScenarioInterface.Faux("un lieu survolé dans la page ne s'entoure pas sur la carte : " + carte.LieuDesigne); ScenarioAccueil.MontrerLInfobulle(cabinet, grenoble);
            for (var f = ScenarioInterface.Finir("un lieu survolé dans la page"); f.MoveNext();) yield return f.Current;
        }

        [ScenarioDeCapture(GROUPE, "07-un-lieu-choisi", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator UnLieuChoisi(Camera camera)
        {
            var (carte, cabinet, _) = ScenarioAccueil.Lire(); GestesDeCapture.Survoler(carte.camera, null); Infobulle.Cacher(cabinet.Ecran.Toile); ScenarioInterface.Cliquer(Carte(GRENOBLE)); yield return null; yield return null;
            if (!Equals(carte.LieuChoisi, (Siege(), GRENOBLE))) throw ScenarioInterface.Faux("un lieu choisi dans la page ne s'entoure pas sur la carte : " + carte.LieuChoisi);
            for (var f = ScenarioInterface.Finir("un lieu choisi dans la page"); f.MoveNext();) yield return f.Current;
        }

        [ScenarioDeCapture(GROUPE, "08-un-lieu-choisi-sur-la-carte", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator UnLieuChoisiSurLaCarte(Camera camera)
        {
            var (carte, cabinet, _) = ScenarioAccueil.Lire(); Cadrer(Siege(), SUR_LA_CARTE, 60); yield return null; yield return null; var bourg = carte.BourgDuLieu(Siege(), SUR_LA_CARTE).Value; Vector2 ici = carte.camera.WorldToScreenPoint(carte.transform.TransformPoint(carte.SurLeSol(bourg.place.x, bourg.place.y, 0f)));
            var survol = carte.GetComponent<FicheDeCellule>(); survol.Survoler(ici); cabinet.Noter(ici, true, false, cabinet.HorsCarte(ici), survol.Survolee); if (!cabinet.Noter(ici, false, true, cabinet.HorsCarte(ici), survol.Survolee)) throw ScenarioInterface.Faux("le clic sur le lieu " + SUR_LA_CARTE + " ne compte pas : un panneau le couvre"); yield return null; yield return null;
            if (!Equals(carte.LieuChoisi, (Siege(), SUR_LA_CARTE)) || cabinet.Province.LieuAllume != SUR_LA_CARTE) throw ScenarioInterface.Faux("un lieu choisi sur la carte ne s'allume pas dans la page : " + carte.LieuChoisi + ", la page allume " + cabinet.Province.LieuAllume);
            for (var f = ScenarioInterface.Finir("un lieu choisi sur la carte"); f.MoveNext();) yield return f.Current;
        }

        [ScenarioDeCapture(GROUPE, "09-une-autre-province", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator UneAutreProvince(Camera camera)
        {
            Cadrer(MILAN, 0, 75); for (var o = Ouvrir(MILAN); o.MoveNext();) yield return o.Current; for (var f = ScenarioInterface.Finir("la province de Milan"); f.MoveNext();) yield return f.Current;
        }
        [ScenarioDeCapture(GROUPE, "10-la-plaine", Largeur = LARGEUR, Hauteur = HAUTEUR)] static IEnumerator LaPlaine(Camera c) => Vue(MILAN, 0, 75);

        // --- Les gestes ----------------------------------------------------------------------------------------------------------------------------

        static long Siege() => ScenarioInterface.Etat().Siege ?? throw ScenarioInterface.Faux("le siège du pays n'est pas servi");
        static Button Carte(long rang) { var (_, cabinet, _) = ScenarioAccueil.Lire(); string nom = "Lieu " + cabinet.LectureDeLaProvince.Montree.Lieux[(int)rang].Nom; return ScenarioInterface.Bouton(cabinet.Volet.Cadre, nom); }
        // La vue menée au-dessus d'un lieu, au milieu de ce que l'interface laisse libre.
        static void Cadrer(long cellule, long rang, float demi)
        {
            var (carte, _, guerre) = ScenarioAccueil.Lire(); var bourg = carte.BourgDuLieu(cellule, rang) ?? throw ScenarioInterface.Faux("la carte ne place pas le lieu " + rang + " de la terre " + cellule); ScenarioAccueil.Viser(carte, guerre, bourg.place, demi);
        }
        static IEnumerator Vue(long cellule, long rang, float demi)
        {
            var (_, cabinet, _) = ScenarioAccueil.Lire(); if (cabinet.Volet.Montree != null) cabinet.Volet.Fermer(); yield return null; Cadrer(cellule, rang, demi); yield return null; for (var f = ScenarioInterface.Finir("la terre " + cellule + " à " + demi + " km"); f.MoveNext();) yield return f.Current;
        }
        // Une province ouverte comme d'un clic : sa page est lue, et toutes ses images sont prises.
        static IEnumerator Ouvrir(long cellule)
        {
            var (_, cabinet, _) = ScenarioAccueil.Lire(); cabinet.Ecran.Main.Garder(cellule); yield return null; var lecture = cabinet.LectureDeLaProvince; var photos = cabinet.GetComponent<PhotosDeProvince>();
            for (var a = AttentesDeCapture.Jusqua(() => lecture.Montree?.CellId == cellule && !photos.EnAttente, () => "la province " + cellule + " ne s'ouvre pas : " + lecture.Absence + ", " + photos.Prises + " images prises"); a.MoveNext();) yield return null; yield return null;
        }
        // La page tient entière sous le bandeau : rien à faire défiler.
        static void Tient()
        {
            var (_, cabinet, _) = ScenarioAccueil.Lire(); Canvas.ForceUpdateCanvases(); var glisse = cabinet.Volet.Cadre.GetComponentInChildren<ScrollRect>(); float page = glisse.content.rect.height, vue = glisse.viewport.rect.height; Debug.Log("CAPTURE carte de près : la page prend " + page + " points, le volet en montre " + vue);
            if (page > vue + .5f) throw ScenarioInterface.Faux("la page de la capitale dépasse le volet : " + page + " points pour " + vue);
        }
    }
}
