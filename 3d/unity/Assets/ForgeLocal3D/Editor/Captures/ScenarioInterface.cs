using System;
using System.Collections;
using System.Linq;
using Forge.Interface;
using Forge.Interface.Editor;
using Forge.Pont;
using UnityEngine;
using UnityEngine.UI;

namespace ForgeLocal3D.Captures
{
    // Toute l'interface de la carte, branchée au vrai service et menée à la souris, en 1920 × 1080, la Savoie jouée (avec l'IA : -forgeServiceIa) :
    //   01 l'accueil ; 02 le pays pris ; 03 à 12 chaque page du volet et ses onglets ; 13 à 16 la province de la capitale et ce qui s'y bâtit, celle qui a le plus de lieux, celle d'un vassal
    //   et celle du voisin le plus proche ; 17 le plan du bourg ; 18 une caserne commandée ; 19 une infobulle ; 20 le menu ; 21 la guerre au voisin, à
    //   confirmer ; 22 la levée, la caserne bâtie ; 23 l'armée tenue ; 24 la marche visée au clic droit, sa route et ses jours ; 25 le siège ; 26 la paix
    //   blanche, que l'autre refuserait ; 27 celle que le joueur compose, qu'il accepterait ; 28 la paix signée, la guerre finie.
    // Chaque image échoue si une réponse du service ne se lit pas, si une commande est muette ou sans icône, si un texte sort de sa boîte, si un identifiant du monde se lit (`DefautsDeLEcran`), si un
    // nom inventé est écrit à la place d'un pays (`TextesDeCapture`), ou si l'écran ne montre pas ce que le geste demande. Un pas part de ce que le précédent
    // a laissé : le groupe se joue entier. Le voisin, le vassal et les jours se tirent de ce que le monde sert.
    static class ScenarioInterface
    {
        const string GROUPE = "interface", FERMER = "Fermer", CONFIRMER = "Confirmer"; const int LARGEUR = ScenarioAccueil.LARGEUR, HAUTEUR = ScenarioAccueil.HAUTEUR;
        const double STABLE_S = 1.5;
        static long voisin; // la terre du plus proche pays qui n'est pas aux siens, trouvée au pas 16

        [ScenarioDeCapture(GROUPE, "01-accueil", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator Accueil(Camera camera)
        {
            for (var o = ScenarioAccueil.OuvrirLaCarte(); o.MoveNext();) yield return o.Current;
            var (_, cabinet, _) = ScenarioAccueil.Lire(); var accueil = cabinet.Accueil;
            // Un départ dont la ville est bâtie est pris d'avance : « Commencer » suffit.
            for (var a = AttentesDeCapture.Jusqua(() => accueil.Montree != null && accueil.Commencer.interactable && accueil.TexteDeLaFiche.EndsWith(ScenarioAccueil.VILLE_BATIE, StringComparison.Ordinal),
                () => "aucun départ pris d'avance : « " + accueil.TexteDuNom + " » « " + accueil.TexteDeLaFiche + " »"); a.MoveNext();) yield return null;
            for (var f = Finir("l'accueil"); f.MoveNext();) yield return f.Current;
        }

        [ScenarioDeCapture(GROUPE, "02-pays-pris", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator PaysPris(Camera camera)
        {
            var (_, cabinet, _) = ScenarioAccueil.Lire(); string nom = cabinet.Accueil.TexteDuNom;
            for (var c = ScenarioAccueil.Commencer(cabinet); c.MoveNext();) yield return c.Current;
            var bandeau = cabinet.Ecran.Bandeau; for (var a = AttentesDeCapture.Jusqua(() => bandeau.NomEcrit == nom && BandeauDuMonde.CELLULES.All(x => bandeau.Valeur(x) != MotsDuPays.ABSENTE),
                () => "le bandeau de « " + nom + " » dit « " + bandeau.NomEcrit + " » : " + string.Join(", ", BandeauDuMonde.CELLULES.Select(x => x + " " + bandeau.Valeur(x)))); a.MoveNext();) yield return null;
            for (var f = Finir("le pays pris"); f.MoveNext();) yield return f.Current;
        }

        [ScenarioDeCapture(GROUPE, "03-pays", Largeur = LARGEUR, Hauteur = HAUTEUR)] static IEnumerator P03(Camera c) => Page(PagesDuPays.PAYS, PagesDuPays.GOUVERNEMENT);
        [ScenarioDeCapture(GROUPE, "03-pays-conseil", Largeur = LARGEUR, Hauteur = HAUTEUR)] static IEnumerator P03d(Camera c) => Page(PagesDuPays.PAYS, PagesDuPays.CONSEIL);
        [ScenarioDeCapture(GROUPE, "03-pays-famille", Largeur = LARGEUR, Hauteur = HAUTEUR)] static IEnumerator P03e(Camera c) => Page(PagesDuPays.PAYS, PagesDuPays.FAMILLE);
        [ScenarioDeCapture(GROUPE, "03-pays-ordres", Largeur = LARGEUR, Hauteur = HAUTEUR)] static IEnumerator P03b(Camera c) => Page(PagesDuPays.PAYS, PagesDuPays.ORDRES);
        [ScenarioDeCapture(GROUPE, "03-pays-lois", Largeur = LARGEUR, Hauteur = HAUTEUR)] static IEnumerator P03c(Camera c) => Page(PagesDuPays.PAYS, PagesDuPays.LOIS);
        [ScenarioDeCapture(GROUPE, "04-economie", Largeur = LARGEUR, Hauteur = HAUTEUR)] static IEnumerator P04(Camera c) => Page(PagesDuPays.ECONOMIE, PagesDuPays.RESERVES);
        [ScenarioDeCapture(GROUPE, "04-tresor", Largeur = LARGEUR, Hauteur = HAUTEUR)] static IEnumerator P04b(Camera c) => Page(PagesDuPays.ECONOMIE, PagesDuPays.TRESOR);
        [ScenarioDeCapture(GROUPE, "04-commerce", Largeur = LARGEUR, Hauteur = HAUTEUR)] static IEnumerator P04c(Camera c) => Page(PagesDuPays.ECONOMIE, PagesDuPays.COMMERCE);
        [ScenarioDeCapture(GROUPE, "04-dettes", Largeur = LARGEUR, Hauteur = HAUTEUR)] static IEnumerator P04d(Camera c) => Page(PagesDuPays.ECONOMIE, PagesDuPays.DETTES);
        [ScenarioDeCapture(GROUPE, "05-terres", Largeur = LARGEUR, Hauteur = HAUTEUR)] static IEnumerator P05(Camera c) => Page(PagesDuPays.TERRES, PagesDuPays.VOS_TERRES);
        [ScenarioDeCapture(GROUPE, "06-vassaux", Largeur = LARGEUR, Hauteur = HAUTEUR)] static IEnumerator P06(Camera c) => Page(PagesDuPays.TERRES, PagesDuPays.VASSAUX);
        // Le premier de la liste, le plus mécontent, ouvre sa page d'un clic.
        [ScenarioDeCapture(GROUPE, "06b-un-vassal", Largeur = LARGEUR, Hauteur = HAUTEUR)] static IEnumerator P06b(Camera c) => UnAutre(PageServie.VASSAUX, PageServie.VASSAL, PagesDuPays.UN_VASSAL);
        // De la page montrée, la première rangée qui mène à celle-ci est cliquée ; sous un même nom, c'est la plus basse : les listes où l'on choisit ferment leur page.
        static IEnumerator UnAutre(string liste, string servie, string page)
        {
            var (_, cabinet, _) = ScenarioAccueil.Lire(); var volet = cabinet.Volet; var choisie = cabinet.Ecran.Main.Page(liste, null).Donnees.Sections.SelectMany(s => s.Rangees).First(r => r.Vers != null && r.Vers.Quoi == servie); Cliquer(volet.Cadre.GetComponentsInChildren<Button>().Where(b => b.name == choisie.Nom).OrderBy(b => b.transform.position.y).First()); yield return null;
            for (var a = AttentesDeCapture.Jusqua(() => volet.Montree?.Nom == page && DefautsDeLEcran.Textes(volet.Cadre).All(t => t.text != MotsDuPays.EN_LECTURE), () => "la page « " + page + " » ne s'ouvre pas"); a.MoveNext();) yield return null;
            for (var f = Finir("« " + page + " », " + choisie.Nom); f.MoveNext();) yield return f.Current;
        }
        [ScenarioDeCapture(GROUPE, "07-armees", Largeur = LARGEUR, Hauteur = HAUTEUR)] static IEnumerator P07(Camera c) => Page(PagesDuPays.ARMEES);
        [ScenarioDeCapture(GROUPE, "08-diplomatie", Largeur = LARGEUR, Hauteur = HAUTEUR)] static IEnumerator P08(Camera c) => Page(PagesDuPays.DIPLOMATIE, PagesDuPays.AFFAIRES);
        [ScenarioDeCapture(GROUPE, "09-intrigues", Largeur = LARGEUR, Hauteur = HAUTEUR)] static IEnumerator P09b(Camera c) => Page(PagesDuPays.DIPLOMATIE, PagesDuPays.INTRIGUES);
        [ScenarioDeCapture(GROUPE, "09-intrigues-contre", Largeur = LARGEUR, Hauteur = HAUTEUR)] static IEnumerator P09c(Camera c) => UnAutre(PageServie.INTRIGUE, PageServie.INTRIGUER, PagesDuPays.INTRIGUER);
        [ScenarioDeCapture(GROUPE, "09-l-empire", Largeur = LARGEUR, Hauteur = HAUTEUR)] static IEnumerator P09d(Camera c) => Page(PagesDuPays.DIPLOMATIE, PagesDuPays.L_EMPIRE);
        [ScenarioDeCapture(GROUPE, "09-l-eglise", Largeur = LARGEUR, Hauteur = HAUTEUR)] static IEnumerator P09e(Camera c) => Page(PagesDuPays.DIPLOMATIE, PagesDuPays.L_EGLISE);
        [ScenarioDeCapture(GROUPE, "09-les-pays", Largeur = LARGEUR, Hauteur = HAUTEUR)] static IEnumerator P09(Camera c) => Page(PagesDuPays.DIPLOMATIE, PagesDuPays.LES_PAYS);
        [ScenarioDeCapture(GROUPE, "10-chantiers", Largeur = LARGEUR, Hauteur = HAUTEUR)] static IEnumerator P10(Camera c) => Page(PagesDuPays.CHANTIERS);
        [ScenarioDeCapture(GROUPE, "11-chronique-chez-vous", Largeur = LARGEUR, Hauteur = HAUTEUR)] static IEnumerator P11(Camera c) => Page(PagesDuPays.CHRONIQUE, "Chez vous");
        [ScenarioDeCapture(GROUPE, "12-chronique-le-monde", Largeur = LARGEUR, Hauteur = HAUTEUR)] static IEnumerator P12(Camera c) => Page(PagesDuPays.CHRONIQUE, "Le monde");

        [ScenarioDeCapture(GROUPE, "12-missions", Largeur = LARGEUR, Hauteur = HAUTEUR)] static IEnumerator P12b(Camera c) => Page(PagesDuPays.MISSIONS);

        [ScenarioDeCapture(GROUPE, "13-province", Largeur = LARGEUR, Hauteur = HAUTEUR)] static IEnumerator P13(Camera c) => Province(() => Etat().Siege ?? throw Faux("le siège du pays n'est pas servi"), "la province de la capitale", null);
        // Ce qui peut s'y bâtir, puis les spécialités qu'elle peut prendre : chaque liste s'ouvre à la place du reste de la page.
        [ScenarioDeCapture(GROUPE, "13-province-batir", Largeur = LARGEUR, Hauteur = HAUTEUR)] static IEnumerator P13b(Camera c) => Liste(PageDeProvince.BATIR);
        [ScenarioDeCapture(GROUPE, "13-province-specialites", Largeur = LARGEUR, Hauteur = HAUTEUR)] static IEnumerator P13c(Camera c) => Liste(PageDeProvince.SPECIALITE);
        static IEnumerator Liste(string nom)
        {
            var volet = ScenarioAccueil.Lire().Item2.Volet; Cliquer(Bouton(volet.Cadre, nom)); yield return null; if (!volet.Cadre.GetComponentsInChildren<Button>().Any(b => b.name == PageDeProvince.RETOUR)) throw Faux("la liste « " + nom + " » ne s'ouvre pas"); for (var f = Finir("la liste « " + nom + " »"); f.MoveNext();) yield return f.Current;
        }
        [ScenarioDeCapture(GROUPE, "14-ses-lieux", Largeur = LARGEUR, Hauteur = HAUTEUR)] static IEnumerator P14(Camera c) => Province(LaPlusPeuplee, "la province qui a le plus de lieux", null);
        [ScenarioDeCapture(GROUPE, "15-vassal", Largeur = LARGEUR, Hauteur = HAUTEUR)] static IEnumerator P15(Camera c) =>
            Province(() => Etat().Registre.Vassaux.Select(v => v.CellId).Where(v => v != Etat().Siege).DefaultIfEmpty(-1).First(), "la province d'un vassal", "La province");
        [ScenarioDeCapture(GROUPE, "16-voisin", Largeur = LARGEUR, Hauteur = HAUTEUR)] static IEnumerator P16(Camera c) => Province(() => voisin = Voisin(), "la province d'un voisin", "La province");

        [ScenarioDeCapture(GROUPE, "17-plan-du-bourg", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator PlanDuBourg(Camera camera)
        {
            var (carte, cabinet, _) = ScenarioAccueil.Lire(); for (var t = Terre(Etat().Siege.Value); t.MoveNext();) yield return t.Current;
            Cliquer(Bouton(cabinet.Volet.Cadre, PageDeProvince.PLAN)); var bourg = cabinet.Bourg;
            for (var a = AttentesDeCapture.Jusqua(() => bourg.Ouvert && bourg.Plan != null, () => "le plan du bourg ne s'ouvre pas : " + bourg.Absence); a.MoveNext();) yield return null;
            for (var f = Finir("le plan du bourg"); f.MoveNext();) yield return f.Current;
        }

        [ScenarioDeCapture(GROUPE, "18-caserne", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator Caserne(Camera camera)
        {
            var (_, cabinet, _) = ScenarioAccueil.Lire(); if (cabinet.Bourg.Ouvert) { Cliquer(Bouton(cabinet.Bourg.Cadre, FERMER)); yield return null; } for (var t = Terre(Etat().Siege.Value); t.MoveNext();) yield return t.Current;
            Cliquer(Bouton(cabinet.Volet.Cadre, PageDeProvince.BATIR)); yield return null; for (var o = Ordonner(cabinet.Volet.Cadre, "Caserne"); o.MoveNext();) yield return o.Current; for (var p = Passer(1); p.MoveNext();) yield return p.Current;
            for (var a = AttentesDeCapture.Jusqua(() => Etat().Registre?.Chantiers.Count > 0 && cabinet.Affaires.Cadre.gameObject.activeInHierarchy, () => "le chantier de la caserne ne paraît pas parmi les affaires"); a.MoveNext();) yield return null;
            for (var f = Finir("la caserne commandée"); f.MoveNext();) yield return f.Current;
        }

        [ScenarioDeCapture(GROUPE, "19-infobulle", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator UneInfobulle(Camera camera)
        {
            var (_, cabinet, _) = ScenarioAccueil.Lire(); cabinet.Volet.Fermer(); yield return null;
            ScenarioAccueil.MontrerLInfobulle(cabinet, cabinet.Ecran.Bandeau.Cadre.GetComponentsInChildren<Button>().First(b => b.name == BandeauDuMonde.CELLULES.First()));
            for (var f = Finir("l'infobulle du grain"); f.MoveNext();) yield return f.Current;
        }

        [ScenarioDeCapture(GROUPE, "20-menu", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator Menu(Camera camera)
        {
            var (_, cabinet, _) = ScenarioAccueil.Lire(); Infobulle.Cacher(cabinet.Ecran.Toile); Cliquer(Bouton(cabinet.Ecran.Temps.Droite, MenuDuJeu.NOM)); yield return null;
            if (!cabinet.Ecran.Menu.Ouvert) throw Faux("le menu ne s'ouvre pas"); for (var f = Finir("le menu"); f.MoveNext();) yield return f.Current;
        }

        [ScenarioDeCapture(GROUPE, "21-guerre", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator Guerre(Camera camera)
        {
            var (_, cabinet, _) = ScenarioAccueil.Lire(); if (cabinet.Ecran.Menu.Ouvert) { Cliquer(Bouton(cabinet.Ecran.Menu.Cadre, FERMER)); yield return null; } for (var t = Terre(voisin); t.MoveNext();) yield return t.Current;
            Cliquer(Bouton(cabinet.Volet.Cadre, PageDeProvince.DECLARER)); yield return null; if (!cabinet.Ecran.Fenetre.Ouverte) throw Faux("la guerre ne se confirme pas");
            for (var f = Finir("la guerre à confirmer"); f.MoveNext();) yield return f.Current;
        }

        [ScenarioDeCapture(GROUPE, "22-levee", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator Levee(Camera camera)
        {
            var (_, cabinet, _) = ScenarioAccueil.Lire(); for (var o = Ordonner(cabinet.Ecran.Fenetre.Cadre, CONFIRMER); o.MoveNext();) yield return o.Current;
            // La guerre s'ouvre le lendemain, la caserne s'achève quelques jours après ce qu'elle annonce.
            int jours = (int)Etat().Registre.Chantiers.Max(c => c.Jours) + 3; for (var p = Passer(jours); p.MoveNext();) yield return p.Current;
            for (var a = AttentesDeCapture.Jusqua(() => Etat().Guerres.Any() && Etat().Ordres?.Levee.Refus == null, () => "après " + jours + " jours : " + Etat().Guerres.Count() + " guerre, levée « " + Etat().Ordres?.Levee.Refus + " »"); a.MoveNext();) yield return null;
            for (var p = Page(PagesDuPays.ARMEES); p.MoveNext();) yield return p.Current;
        }

        [ScenarioDeCapture(GROUPE, "23-armee", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator Armee(Camera camera)
        {
            var (_, cabinet, _) = ScenarioAccueil.Lire(); for (var o = Ordonner(cabinet.Volet.Cadre, "Lever l'ost"); o.MoveNext();) yield return o.Current; for (var p = Passer(1); p.MoveNext();) yield return p.Current;
            for (var a = AttentesDeCapture.Jusqua(() => Etat().Ordres?.Armees.Count == 1, () => "l'armée levée n'est pas servie : " + Etat().Ordres?.Armees.Count); a.MoveNext();) yield return null; yield return null;
            Cliquer(Bouton(cabinet.Affaires.Cadre, PagesDuPays.NomDArmee(Etat(), Etat().Ordres.Armees[0]))); yield return null; if (cabinet.Armee.Choisie == null) throw Faux("la ligne de l'armée ne la fait pas tenir");
            for (var f = Finir("l'armée tenue"); f.MoveNext();) yield return f.Current;
        }

        [ScenarioDeCapture(GROUPE, "24-marche", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator Marche(Camera camera)
        {
            var (_, cabinet, guerre) = ScenarioAccueil.Lire(); var armee = cabinet.Armee; cabinet.Volet.Fermer(); yield return null; for (var t = Viser(voisin, true); t.MoveNext();) yield return t.Current;
            for (var a = AttentesDeCapture.Jusqua(() => armee.Marche != null, () => "le monde ne dit rien de la marche vers " + voisin); a.MoveNext();) yield return null; if (armee.Marche.Refus != null) throw Faux("la marche est refusée : " + armee.Marche.Refus);
            yield return null; if (!guerre.EnVisee) throw Faux("la marche visée ne se dessine pas sur la carte");
            // Le clic droit suffit quand les vivres vont jusqu'au bout ; sinon la marche attend l'accord du joueur.
            var tenue = Etat().Ordres.Armees.First(x => x.Identifiant == armee.Choisie); if (PagesDuPays.JoursDeVivres(Etat(), tenue) >= armee.Marche.Jours) for (var a = AttentesDeCapture.Jusqua(EnMarche, () => "le clic droit ne donne pas l'ordre de marche"); a.MoveNext();) yield return null;
            for (var f = Finir("la marche visée"); f.MoveNext();) yield return f.Current;
        }

        // L'ordre de marche est chez le monde, pour le lendemain.
        static bool EnMarche() => Etat().Ordres?.Armees.Any(a => a.Ordre?.Type == OrdreDuJour.MARCHER) == true;
        [ScenarioDeCapture(GROUPE, "25-siege", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator Siege(Camera camera)
        {
            var (_, cabinet, _) = ScenarioAccueil.Lire(); var armee = cabinet.Armee; int jours = (int)armee.Marche.Jours + 2; if (!EnMarche()) for (var o = Ordonner(armee.Cadre, FicheDArmee.CONFIRMER); o.MoveNext();) yield return o.Current; for (var p = Passer(jours); p.MoveNext();) yield return p.Current;
            for (var a = AttentesDeCapture.Jusqua(() => Etat().Ordres?.Armees.Any(x => x.CellId == voisin && x.RefusDuSiege == null) == true, () => "après " + jours + " jours, l'armée est en " + string.Join(", ", Etat().Ordres.Armees.Select(x => x.CellId + " (" + x.RefusDuSiege + ")"))); a.MoveNext();) yield return null; yield return null;
            for (var o = Ordonner(armee.Cadre, FicheDArmee.ASSIEGER); o.MoveNext();) yield return o.Current; for (var p = Passer(3); p.MoveNext();) yield return p.Current;
            for (var a = AttentesDeCapture.Jusqua(() => Etat().Sieges.Any(), () => "le siège n'est pas servi"); a.MoveNext();) yield return null;
            for (var f = Finir("le siège"); f.MoveNext();) yield return f.Current;
        }

        [ScenarioDeCapture(GROUPE, "26-paix", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator Paix(Camera camera)
        {
            var (_, cabinet, _) = ScenarioAccueil.Lire(); cabinet.Armee.Choisir(null); for (var p = Page(PagesDuPays.DIPLOMATIE, PagesDuPays.AFFAIRES); p.MoveNext();) yield return p.Current;
            Cliquer(Bouton(cabinet.Volet.Cadre, PageDeProvince.PAIX)); for (var a = AttentesDeCapture.Jusqua(() => cabinet.Volet.Montree == cabinet.Paix.Page && cabinet.Paix.Devis != null, () => "la paix ne s'ouvre pas au volet, sur « " + cabinet.Volet.Montree?.Nom + " »"); a.MoveNext();) yield return null;
            for (var f = Finir("la paix"); f.MoveNext();) yield return f.Current;
        }

        // Un pays qui ne perd rien refuse une paix blanche ; il accepte celle qui lui rapporte. Le joueur prête hommage, et lit ce que l'autre en pense.
        [ScenarioDeCapture(GROUPE, "27-paix-composee", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator PaixComposee(Camera camera)
        {
            var (_, cabinet, _) = ScenarioAccueil.Lire(); var paix = cabinet.Paix; if (paix.Devis.Accepte != false) throw Faux("la paix blanche ne serait pas refusée : " + Avis(paix));
            Cliquer(cabinet.Volet.Cadre.GetComponentsInChildren<Button>().Last(b => b.name == "Vous cédez")); yield return null; if (cabinet.Volet.OngletMontre.Nom != "Vous cédez") throw Faux("la ligne « Vous cédez » n'ouvre pas son onglet"); Cliquer(Bouton(cabinet.Volet.Cadre, PageDePaix.HOMMAGE)); yield return null; Cliquer(Bouton(cabinet.Volet.Cadre, "Termes"));
            for (var a = AttentesDeCapture.Jusqua(() => paix.Termes.Donne.Hommage && paix.Devis.Accepte == true, () => "l'hommage ne suffit pas : " + Avis(paix)); a.MoveNext();) yield return null;
            for (var f = Finir("la paix composée"); f.MoveNext();) yield return f.Current;
        }

        [ScenarioDeCapture(GROUPE, "28-paix-signee", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator PaixSignee(Camera camera)
        {
            var (_, cabinet, _) = ScenarioAccueil.Lire(); string adverse = cabinet.Paix.Adverse; for (var o = Ordonner(cabinet.Volet.Cadre, PageDePaix.PROPOSER); o.MoveNext();) yield return o.Current;
            // La paix part le lendemain, l'autre y répond le jour d'après, et sa réponse vaut le suivant.
            for (var p = Passer(3); p.MoveNext();) yield return p.Current;
            for (var a = AttentesDeCapture.Jusqua(() => Etat().GuerreAvec(adverse) == null && Etat().Treves.Any(t => t.Avec(Etat().Maison) == adverse), () => "la paix n'est pas signée : la guerre avec " + adverse + " dure"); a.MoveNext();) yield return null;
            // L'hommage prêté lie les deux pays, la carte et la page le disent ; le vassal entre alors dans les guerres de son suzerain.
            for (var a = AttentesDeCapture.Jusqua(() => Etat().Suzerain?.Maison == adverse, () => "l'hommage prêté ne donne pas de suzerain : " + Etat().Suzerain); a.MoveNext();) yield return null;
            for (var p = Page(PagesDuPays.DIPLOMATIE, PagesDuPays.AFFAIRES); p.MoveNext();) yield return p.Current;
        }

        // La carte des marchands autour du pays, à côté de sa page du commerce : les routes qui le paient y sont dorées.
        [ScenarioDeCapture(GROUPE, "29-commerce-sur-la-carte", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator CommerceSurLaCarte(Camera camera)
        {
            var (carte, cabinet, guerre) = ScenarioAccueil.Lire(); var calques = carte.GetComponent<CalquesCarte>(); while (cabinet.Ecran.Fenetre.Ouverte) { cabinet.Ecran.Fenetre.Fermer(); yield return null; }
            Cliquer(calques.Legende.BoutonDu(ModeDeCarte.Commerce).Clic); if (!cabinet.Mener(Etat().Siege.Value)) throw Faux("la carte ne mène pas au siège du pays"); ScenarioAccueil.PoserLaToile(carte, cabinet); guerre.SuivreLaVue();
            for (var a = AttentesDeCapture.Jusqua(() => calques.Routes.Montrees && calques.Routes.Dessinees.chezVous > 0 && calques.Foires.Places.Count > 0, () => "aucune route ne paie le pays : " + calques.Dire(ModeDeCarte.Commerce).EnTexte); a.MoveNext();) yield return null;
            for (var p = Page(PagesDuPays.ECONOMIE, PagesDuPays.COMMERCE); p.MoveNext();) yield return p.Current;
        }
        static string Avis(PageDePaix paix) => paix.Devis.Accepte + ", " + paix.Devis.Total.ToString("R", System.Globalization.CultureInfo.InvariantCulture) + " points, refus « " + paix.Devis.Refus + " »";

        // --- Les gestes ----------------------------------------------------------------------------------------------------------------------------

        internal static EtatDuPays Etat() => ScenarioAccueil.Lire().Item2.Ecran.Etat;
        internal static Button Bouton(Transform racine, string nom)
        {
            var tous = racine.GetComponentsInChildren<Button>(); var choisis = tous.Where(b => b.name == nom).ToArray(); return choisis.Length == 1 ? choisis[0] : throw Faux("« " + nom + " » : " + choisis.Length + " commandes parmi " + string.Join(", ", tous.Select(b => b.name)));
        }
        internal static void Cliquer(Button bouton) => GestesDeCapture.CliquerAuPointeur(ScenarioAccueil.Lire().Item1.camera, bouton);

        // Une commande cliquée dont l'ordre part, et que le monde accepte.
        internal static IEnumerator Ordonner(Transform racine, string nom)
        {
            var depot = ScenarioAccueil.Lire().Item2.Ecran.Main.Depot; int numero = depot.Numero; Cliquer(Bouton(racine, nom));
            for (var a = AttentesDeCapture.Jusqua(() => depot.Numero != numero && !depot.EnVol, () => "« " + nom + " » n'a pas de reçu"); a.MoveNext();) yield return null; if (depot.Recu?.Acceptee != true) throw Faux("« " + nom + " » : " + depot.Dit);
        }
        // Des jours joués par le service, le temps en pause ; l'écran a relu le monde au dernier.
        internal static IEnumerator Passer(int jours)
        {
            var (carte, _, _) = ScenarioAccueil.Lire(); var horloge = carte.GetComponent<HorlogeDeCarte>(); long but = horloge.Lue.Tick + jours; var joues = AttentesDeCapture.PousserTick(carte.port, jours);
            for (var a = AttentesDeCapture.Attendre(joues, jours + " jours à jouer"); a.MoveNext();) yield return null; if (joues.Result.statut != 200) throw Faux(jours + " jours : le service rend " + joues.Result.statut);
            for (var a = AttentesDeCapture.Jusqua(() => horloge.Lue.Tick == but && Etat().Tick == but, () => "l'écran lit le tick " + Etat().Tick + ", le monde est à " + but); a.MoveNext();) yield return null;
        }
        // Une terre amenée au milieu de la partie libre, puis cliquée par le chemin du clic de la carte ; `droit` : par celui du clic droit.
        static IEnumerator Viser(long cellule, bool droit = false)
        {
            var (carte, cabinet, guerre) = ScenarioAccueil.Lire(); if (!cabinet.Mener(cellule)) throw Faux("la carte ne dessine pas la terre " + cellule); ScenarioAccueil.PoserLaToile(carte, cabinet); guerre.SuivreLaVue(); yield return null; yield return null;
            Vector2 ici = carte.camera.ViewportToScreenPoint(carte.Vue.Libre.center); var survol = carte.GetComponent<FicheDeCellule>() ?? throw Faux("pas de survol sur la carte"); survol.Survoler(ici); if (survol.Survolee?.CellId != cellule) throw Faux("sous le milieu de la partie libre, la terre " + survol.Survolee?.CellId + " et non " + cellule);
            if (droit) { cabinet.Diriger(survol.Survolee); yield break; } cabinet.Noter(ici, true, false, cabinet.HorsCarte(ici), survol.Survolee); if (!cabinet.Noter(ici, false, true, cabinet.HorsCarte(ici), survol.Survolee)) throw Faux("le clic sur la terre " + cellule + " ne compte pas : un panneau la couvre");
        }
        // Une terre cliquée : sa province s'ouvre au volet, lue au service.
        static IEnumerator Terre(long cellule)
        {
            var (_, cabinet, _) = ScenarioAccueil.Lire(); for (var v = Viser(cellule); v.MoveNext();) yield return v.Current; var lecture = cabinet.LectureDeLaProvince;
            for (var a = AttentesDeCapture.Jusqua(() => cabinet.Volet.Montree == cabinet.Province.Page && lecture.Montree?.CellId == cellule, () => "la province " + cellule + " ne s'ouvre pas : " + lecture.Absence); a.MoveNext();) yield return null; yield return null; yield return null;
        }
        static IEnumerator Province(Func<long> laquelle, string ou, string onglet)
        {
            long cellule = laquelle(); if (cellule < 0) throw Faux(ou + " : aucune terre"); var (_, cabinet, _) = ScenarioAccueil.Lire(); if (cabinet.LectureDeLaProvince.Montree?.CellId != cellule || cabinet.Volet.Montree != cabinet.Province.Page) for (var t = Terre(cellule); t.MoveNext();) yield return t.Current;
            if (onglet != null && cabinet.Volet.OngletMontre.Nom != onglet) { Cliquer(Bouton(cabinet.Volet.Cadre, onglet)); yield return null; } for (var f = Finir(ou); f.MoveNext();) yield return f.Current;
        }
        // Une page ouverte par son icône au rail, sur cet onglet.
        internal static IEnumerator Page(string nom, string onglet = null)
        {
            var volet = ScenarioAccueil.Lire().Item2.Volet; if (volet.Montree?.Nom != nom) { Cliquer(Bouton(volet.Rail, nom)); yield return null; } if (onglet != null && volet.OngletMontre.Nom != onglet) { Cliquer(Bouton(volet.Cadre, onglet)); yield return null; }
            if (volet.Montree?.Nom != nom || onglet != null && volet.OngletMontre.Nom != onglet) throw Faux("le volet montre « " + volet.Montree?.Nom + ", " + volet.OngletMontre?.Nom + " » et non « " + nom + ", " + onglet + " »");
            for (var a = AttentesDeCapture.Jusqua(() => DefautsDeLEcran.Textes(volet.Cadre).All(t => t.text != MotsDuPays.EN_LECTURE), () => "la page « " + nom + " » reste en lecture"); a.MoveNext();) yield return null;
            for (var f = Finir("la page « " + nom + (onglet == null ? "" : ", " + onglet) + " »"); f.MoveNext();) yield return f.Current;
        }

        // La terre qui a le plus de lieux sur toute la carte ; à égalité, la première.
        static long LaPlusPeuplee() { var carte = ScenarioAccueil.Lire().Item1; return carte.Lue.Cellules.Select((c, rang) => (c.CellId, lieux: carte.Terrain.LieuxDe(rang))).OrderByDescending(t => t.lieux).ThenBy(t => t.CellId).First().CellId; }

        // La terre la plus proche du siège dont le pays n'est ni celui du joueur ni un pays de ses vassaux, et que tient une maison servie.
        static long Voisin()
        {
            var (carte, cabinet, guerre) = ScenarioAccueil.Lire(); var terres = guerre.Terres; string sien = cabinet.Partie.Jouable.Pays.Id; Vector3 Ici(CelluleDeCarte c) => c.Villes.Count > 0 ? carte.PositionSurLaCarte(c.Villes[0].Position, 0f) ?? Vector3.positiveInfinity : Vector3.positiveInfinity;
            var siege = carte.PositionSurLaCarte(cabinet.Partie.Maison.Donnees.Siege.Position.Value, 0f).Value; var autres = carte.Lue.Cellules.Where(c => terres.PaysDe(c.CellId) is string p && p != sien && terres.SuzerainDe(p) != sien && Etat().SiegeDe(Etat().MaisonDuPays(p)) != null).OrderBy(c => (Ici(c) - siege).sqrMagnitude).ToList();
            return autres.Count > 0 ? autres[0].CellId : throw Faux("aucun voisin servi autour du siège");
        }

        // L'écran ne bouge plus pendant STABLE_S, puis il est jugé tout entier ; ce qu'il écrit va au journal.
        internal static IEnumerator Finir(string ou)
        {
            var (carte, cabinet, guerre) = ScenarioAccueil.Lire(); Transform toile = cabinet.Ecran.Toile.transform; string Ecrits() => string.Join(" | ", DefautsDeLEcran.Textes(toile).Select(t => t.text.Replace("\n", " / ")));
            string avant = Ecrits(); double depuis = Time.realtimeSinceStartupAsDouble, fin = depuis + 15; while (Time.realtimeSinceStartupAsDouble - depuis < STABLE_S && Time.realtimeSinceStartupAsDouble < fin) { yield return null; string la = Ecrits(); if (la != avant) { avant = la; depuis = Time.realtimeSinceStartupAsDouble; } }
            Debug.Log("CAPTURE interface : " + ou + " : " + avant); var manques = Etat().Manques.ToArray(); if (manques.Length > 0) throw Faux(ou + " : des réponses ne se lisent pas : " + string.Join(" ; ", manques)); var ids = new[] { cabinet.Partie.Monde?.Donnees?.MaisonDuJoueur, cabinet.Accueil.Montree?.Id, cabinet.Partie.Jouable?.Pays.Id }.Where(i => !string.IsNullOrEmpty(i)).Distinct().ToArray();
            var coupes = DefautsDeLEcran.Coupes(toile); if (coupes.Length > 0) Debug.Log("CAPTURE interface : " + ou + " : coupés : " + string.Join(" | ", coupes)); var defauts = DefautsDeLEcran.Tous(toile, ids); if (defauts.Length > 0) throw Faux(ou + " : " + defauts.Length + " défauts : " + string.Join(" ; ", defauts.Take(12))); TextesDeCapture.Verifier(guerre, cabinet, ou); yield return carte.camera;
        }

        internal static InvalidOperationException Faux(string raison) => new InvalidOperationException("interface : " + raison);
    }
}
