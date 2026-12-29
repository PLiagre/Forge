using System;
using System.Collections;
using Forge.Interface;
using Forge.Pont;
using UnityEngine;

namespace ForgeLocal3D.Captures
{
    // La carte aux trois hauteurs, branchée au vrai service, en 1920 × 1080, la Savoie jouée : la terre de près, les pays à mi-hauteur, la feuille de papier de loin ; au-dessus de
    // la Savoie, de la Flandre, de la Toscane, de l'Andalousie, de la Norvège et du delta du Nil, un jour d'été (`trois-hauteurs-en-ete`) et un jour d'hiver (`trois-hauteurs-en-hiver`).
    // Chaque image échoue si un texte sort de sa boîte, si une commande est muette, ou si la saison servie n'est pas celle de son groupe. Chacune se joue aussi seule.
    static class ScenarioTroisHauteurs
    {
        const string ETE = "trois-hauteurs-en-ete", HIVER = "trois-hauteurs-en-hiver"; const int L = ScenarioAccueil.LARGEUR, H = ScenarioAccueil.HAUTEUR, UN_JOUR_D_ETE = 195, UN_JOUR_D_HIVER = 15;
        const float DE_PRES = 32f, A_MI_HAUTEUR = 170f, DE_LOIN = 900f; // en km, de demi-hauteur de l'image ; de loin, seuls les pays souverains sont nommés
        // Le bourg au milieu de l'image, et ce dont elle s'en écarte, en km : le delta est au nord du Caire.
        static readonly (string nom, long cellule, Vector2 ecart) SAVOIE = ("la Savoie", 10433, Vector2.zero), FLANDRE = ("la Flandre", 10391, Vector2.zero), TOSCANE = ("la Toscane", 10260, Vector2.zero),
            ANDALOUSIE = ("l'Andalousie", 10221, Vector2.zero), NORVEGE = ("la Norvège", 9878, Vector2.zero), DELTA = ("le delta du Nil", 8992, new Vector2(-20f, 75f));

        [ScenarioDeCapture(ETE, "01-savoie-de-pres", Largeur = L, Hauteur = H, Ticks = UN_JOUR_D_ETE)] static IEnumerator E01(Camera c) => Vue(SAVOIE, DE_PRES, true);
        [ScenarioDeCapture(ETE, "02-savoie-a-mi-hauteur", Largeur = L, Hauteur = H)] static IEnumerator E02(Camera c) => Vue(SAVOIE, A_MI_HAUTEUR, true);
        [ScenarioDeCapture(ETE, "03-savoie-de-loin", Largeur = L, Hauteur = H)] static IEnumerator E03(Camera c) => Vue(SAVOIE, DE_LOIN, true);
        [ScenarioDeCapture(ETE, "04-flandre-de-pres", Largeur = L, Hauteur = H)] static IEnumerator E04(Camera c) => Vue(FLANDRE, DE_PRES, true);
        [ScenarioDeCapture(ETE, "05-flandre-a-mi-hauteur", Largeur = L, Hauteur = H)] static IEnumerator E05(Camera c) => Vue(FLANDRE, A_MI_HAUTEUR, true);
        [ScenarioDeCapture(ETE, "06-flandre-de-loin", Largeur = L, Hauteur = H)] static IEnumerator E06(Camera c) => Vue(FLANDRE, DE_LOIN, true);
        [ScenarioDeCapture(ETE, "07-toscane-de-pres", Largeur = L, Hauteur = H)] static IEnumerator E07(Camera c) => Vue(TOSCANE, DE_PRES, true);
        [ScenarioDeCapture(ETE, "08-toscane-a-mi-hauteur", Largeur = L, Hauteur = H)] static IEnumerator E08(Camera c) => Vue(TOSCANE, A_MI_HAUTEUR, true);
        [ScenarioDeCapture(ETE, "09-toscane-de-loin", Largeur = L, Hauteur = H)] static IEnumerator E09(Camera c) => Vue(TOSCANE, DE_LOIN, true);
        [ScenarioDeCapture(ETE, "10-andalousie-de-pres", Largeur = L, Hauteur = H)] static IEnumerator E10(Camera c) => Vue(ANDALOUSIE, DE_PRES, true);
        [ScenarioDeCapture(ETE, "11-andalousie-a-mi-hauteur", Largeur = L, Hauteur = H)] static IEnumerator E11(Camera c) => Vue(ANDALOUSIE, A_MI_HAUTEUR, true);
        [ScenarioDeCapture(ETE, "12-andalousie-de-loin", Largeur = L, Hauteur = H)] static IEnumerator E12(Camera c) => Vue(ANDALOUSIE, DE_LOIN, true);
        [ScenarioDeCapture(ETE, "13-norvege-de-pres", Largeur = L, Hauteur = H)] static IEnumerator E13(Camera c) => Vue(NORVEGE, DE_PRES, true);
        [ScenarioDeCapture(ETE, "14-norvege-a-mi-hauteur", Largeur = L, Hauteur = H)] static IEnumerator E14(Camera c) => Vue(NORVEGE, A_MI_HAUTEUR, true);
        [ScenarioDeCapture(ETE, "15-norvege-de-loin", Largeur = L, Hauteur = H)] static IEnumerator E15(Camera c) => Vue(NORVEGE, DE_LOIN, true);
        [ScenarioDeCapture(ETE, "16-delta-de-pres", Largeur = L, Hauteur = H)] static IEnumerator E16(Camera c) => Vue(DELTA, DE_PRES, true);
        [ScenarioDeCapture(ETE, "17-delta-a-mi-hauteur", Largeur = L, Hauteur = H)] static IEnumerator E17(Camera c) => Vue(DELTA, A_MI_HAUTEUR, true);
        [ScenarioDeCapture(ETE, "18-delta-de-loin", Largeur = L, Hauteur = H)] static IEnumerator E18(Camera c) => Vue(DELTA, DE_LOIN, true);

        [ScenarioDeCapture(HIVER, "01-savoie-de-pres", Largeur = L, Hauteur = H, Ticks = UN_JOUR_D_HIVER)] static IEnumerator H01(Camera c) => Vue(SAVOIE, DE_PRES, false);
        [ScenarioDeCapture(HIVER, "02-savoie-a-mi-hauteur", Largeur = L, Hauteur = H)] static IEnumerator H02(Camera c) => Vue(SAVOIE, A_MI_HAUTEUR, false);
        [ScenarioDeCapture(HIVER, "03-savoie-de-loin", Largeur = L, Hauteur = H)] static IEnumerator H03(Camera c) => Vue(SAVOIE, DE_LOIN, false);
        [ScenarioDeCapture(HIVER, "04-flandre-de-pres", Largeur = L, Hauteur = H)] static IEnumerator H04(Camera c) => Vue(FLANDRE, DE_PRES, false);
        [ScenarioDeCapture(HIVER, "05-flandre-a-mi-hauteur", Largeur = L, Hauteur = H)] static IEnumerator H05(Camera c) => Vue(FLANDRE, A_MI_HAUTEUR, false);
        [ScenarioDeCapture(HIVER, "06-flandre-de-loin", Largeur = L, Hauteur = H)] static IEnumerator H06(Camera c) => Vue(FLANDRE, DE_LOIN, false);
        [ScenarioDeCapture(HIVER, "07-toscane-de-pres", Largeur = L, Hauteur = H)] static IEnumerator H07(Camera c) => Vue(TOSCANE, DE_PRES, false);
        [ScenarioDeCapture(HIVER, "08-toscane-a-mi-hauteur", Largeur = L, Hauteur = H)] static IEnumerator H08(Camera c) => Vue(TOSCANE, A_MI_HAUTEUR, false);
        [ScenarioDeCapture(HIVER, "09-toscane-de-loin", Largeur = L, Hauteur = H)] static IEnumerator H09(Camera c) => Vue(TOSCANE, DE_LOIN, false);
        [ScenarioDeCapture(HIVER, "10-andalousie-de-pres", Largeur = L, Hauteur = H)] static IEnumerator H10(Camera c) => Vue(ANDALOUSIE, DE_PRES, false);
        [ScenarioDeCapture(HIVER, "11-andalousie-a-mi-hauteur", Largeur = L, Hauteur = H)] static IEnumerator H11(Camera c) => Vue(ANDALOUSIE, A_MI_HAUTEUR, false);
        [ScenarioDeCapture(HIVER, "12-andalousie-de-loin", Largeur = L, Hauteur = H)] static IEnumerator H12(Camera c) => Vue(ANDALOUSIE, DE_LOIN, false);
        [ScenarioDeCapture(HIVER, "13-norvege-de-pres", Largeur = L, Hauteur = H)] static IEnumerator H13(Camera c) => Vue(NORVEGE, DE_PRES, false);
        [ScenarioDeCapture(HIVER, "14-norvege-a-mi-hauteur", Largeur = L, Hauteur = H)] static IEnumerator H14(Camera c) => Vue(NORVEGE, A_MI_HAUTEUR, false);
        [ScenarioDeCapture(HIVER, "15-norvege-de-loin", Largeur = L, Hauteur = H)] static IEnumerator H15(Camera c) => Vue(NORVEGE, DE_LOIN, false);
        [ScenarioDeCapture(HIVER, "16-delta-de-pres", Largeur = L, Hauteur = H)] static IEnumerator H16(Camera c) => Vue(DELTA, DE_PRES, false);
        [ScenarioDeCapture(HIVER, "17-delta-a-mi-hauteur", Largeur = L, Hauteur = H)] static IEnumerator H17(Camera c) => Vue(DELTA, A_MI_HAUTEUR, false);
        [ScenarioDeCapture(HIVER, "18-delta-de-loin", Largeur = L, Hauteur = H)] static IEnumerator H18(Camera c) => Vue(DELTA, DE_LOIN, false);

        // La vue menée au-dessus d'un pays, au milieu de ce que l'interface laisse libre ; la partie s'ouvre à la première.
        static IEnumerator Vue((string nom, long cellule, Vector2 ecart) pays, float demi, bool ete)
        {
            if (UnityEngine.Object.FindFirstObjectByType<CabinetDeCarte>() == null) for (var o = Jouer(); o.MoveNext();) yield return o.Current;
            var (carte, cabinet, guerre) = ScenarioAccueil.Lire(); if (cabinet.Volet.Montree != null) cabinet.Volet.Fermer(); yield return null;
            long jour = guerre.Terres.Date.JourDeLAnnee; if (Math.Abs(jour - (ete ? UN_JOUR_D_ETE : UN_JOUR_D_HIVER)) > 20) throw ScenarioInterface.Faux("échantillon faussé : le monde est au jour " + jour + " de l'année");
            var bourg = carte.BourgDuLieu(pays.cellule, 0) ?? throw ScenarioInterface.Faux("la carte ne place pas " + pays.nom); ScenarioAccueil.Viser(carte, guerre, bourg.place + pays.ecart, demi); yield return null;
            for (var f = ScenarioInterface.Finir(pays.nom + " à " + demi + " km"); f.MoveNext();) yield return f.Current;
        }
        static IEnumerator Jouer()
        {
            for (var o = ScenarioAccueil.OuvrirLaCarte(); o.MoveNext();) yield return o.Current; var (_, cabinet, _) = ScenarioAccueil.Lire(); var accueil = cabinet.Accueil;
            for (var a = AttentesDeCapture.Jusqua(() => accueil.Montree != null && accueil.Commencer.interactable && accueil.TexteDeLaFiche.EndsWith(ScenarioAccueil.VILLE_BATIE, StringComparison.Ordinal), () => "aucun départ pris d'avance : « " + accueil.TexteDuNom + " »"); a.MoveNext();) yield return null;
            for (var c = ScenarioAccueil.Commencer(cabinet); c.MoveNext();) yield return c.Current;
            for (var a = AttentesDeCapture.Jusqua(() => ScenarioInterface.Etat().Siege != null && ScenarioInterface.Etat().Registre != null, () => "le pays pris n'est pas lu"); a.MoveNext();) yield return null;
        }
    }
}
