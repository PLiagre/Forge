using System;
using System.Collections;
using System.Linq;
using System.Threading.Tasks;
using Forge.Interface;
using Forge.Pont;
using UnityEngine;
using static ForgeLocal3D.Captures.ScenarioInterface;

namespace ForgeLocal3D.Captures
{
    // Ce que le monde annonce à un pays en guerre, branché au vrai service et mené à la souris, en 1920 × 1080, avec l'IA (-forgeServiceIa) :
    //   1 l'événement à trancher, ouvert de lui-même dès le pays pris, après les décisions plus pressées ; 2 tranché, la décision suivante remise à plus tard : les alertes en fanions, et ce que dit la plus grave ;
    //   3 un clic sur celle d'une terre : la carte y est, sa province ouverte ; 4 l'offre de paix, ouverte d'un clic ; 5 acceptée : la guerre finit.
    // Le pays n'est pas écrit : c'est le premier qu'une paix proposée et un événement attendent, cherché jour après jour à partir de JOUR. Un pas part de ce
    // que le précédent a laissé : le groupe se joue entier.
    static class ScenarioAlertes
    {
        const string GROUPE = "alertes", EVENEMENT = "evenement", OFFRE = "offre"; const int LARGEUR = ScenarioAccueil.LARGEUR, HAUTEUR = ScenarioAccueil.HAUTEUR, JOUR = 205, RECHERCHE = 60; static readonly TimeSpan DELAI = TimeSpan.FromSeconds(30);
        // Les alertes qui ouvrent une page du pays, et non une terre.
        static readonly string[] SANS_TERRE = { "chantier", "acheve", "grenier", "paix" };
        static DecisionServie Decision(string sorte) => Etat().Decisions?.Decisions.FirstOrDefault(d => d.Cle.StartsWith(sorte + ":", StringComparison.Ordinal));

        [ScenarioDeCapture(GROUPE, "1-evenement", Largeur = LARGEUR, Hauteur = HAUTEUR, Ticks = JOUR)]
        static IEnumerator Evenement(Camera camera)
        {
            for (var o = ScenarioAccueil.OuvrirLaCarte(); o.MoveNext();) yield return o.Current; var (carte, cabinet, guerre) = ScenarioAccueil.Lire(); string maison = null;
            var horloge = carte.GetComponent<HorlogeDeCarte>(); for (var a = AttentesDeCapture.Jusqua(() => horloge.Lue != null, () => "l'horloge n'est pas servie : " + horloge.Absence); a.MoveNext();) yield return null; long tick = horloge.Lue.Tick;
            for (int jour = 0; maison == null; jour++)
            {
                if (jour > RECHERCHE) throw Faux("du jour " + JOUR + " au jour " + (JOUR + RECHERCHE) + ", aucun pays n'attend à la fois une paix et un événement");
                if (jour > 0) { var joue = AttentesDeCapture.PousserTick(carte.port); for (var a = AttentesDeCapture.Attendre(joue, "un jour à jouer"); a.MoveNext();) yield return null; if (joue.Result.statut != 200) throw Faux("un jour : le service rend " + joue.Result.statut); tick++; }
                var presse = Task.Run(() => Presse(carte.port)); for (var a = AttentesDeCapture.Attendre(presse, "les offres de paix du jour"); a.MoveNext();) yield return null; maison = presse.Result;
            }
            // Les jours joués ici, l'horloge de l'écran les a relus : « Commencer » compte le sien à partir d'elle.
            for (var a = AttentesDeCapture.Jusqua(() => horloge.Lue.Tick == tick, () => "l'horloge est au tick " + horloge.Lue.Tick + ", le monde au tick " + tick); a.MoveNext();) yield return null;
            string pays = guerre.Terres.Pays.FirstOrDefault(p => p.Maison?.Id == maison)?.Nom ?? throw Faux("la maison " + maison + " ne tient aucun pays de la carte");
            for (var d = ScenarioAccueil.Designer(cabinet, guerre, pays); d.MoveNext();) yield return d.Current; for (var c = ScenarioAccueil.Commencer(cabinet); c.MoveNext();) yield return c.Current;
            // Une décision plus pressée s'ouvre d'abord ; remise à plus tard, elle laisse la place à la suivante.
            var fenetre = cabinet.Ecran.Fenetre; for (string passee = null; ;)
            {
                for (var a = AttentesDeCapture.Jusqua(() => fenetre.Ouverte && fenetre.Cle != passee && Decision(EVENEMENT) != null, () => pays + " : après « " + passee + " », aucune décision ne s'ouvre d'elle-même ; il y a " + string.Join(", ", Etat().Decisions?.Decisions.Select(d => d.Cle) ?? new string[0])); a.MoveNext();) yield return null;
                if (fenetre.Cle == Decision(EVENEMENT).Cle) break; passee = fenetre.Cle; Cliquer(Bouton(fenetre.Cadre, FenetreAChoix.PLUS_TARD)); yield return null;
            }
            for (var f = Finir("l'événement à trancher"); f.MoveNext();) yield return f.Current;
        }

        [ScenarioDeCapture(GROUPE, "2-alertes", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator Alertes(Camera camera)
        {
            var (_, cabinet, _) = ScenarioAccueil.Lire(); var x = Decision(EVENEMENT); var choix = x.Choix.Select(c => c.Geste).FirstOrDefault(g => g.Refus == null) ?? throw Faux("« " + x.Titre + " » n'offre aucun choix");
            for (var o = Ordonner(cabinet.Ecran.Fenetre.Cadre, choix.Nom); o.MoveNext();) yield return o.Current; for (var p = Passer(1); p.MoveNext();) yield return p.Current; var rangee = cabinet.Ecran.Alertes;
            for (var a = AttentesDeCapture.Jusqua(() => Decision(EVENEMENT) == null && RienNEstOuvert(cabinet.Ecran.Fenetre, x.Cle) && rangee.Montrees.Count > 1 && rangee.Montrees.All(m => m.Sorte != EVENEMENT),
                () => "« " + choix.Nom + " » ne tranche pas : les alertes sont " + string.Join(", ", rangee.Montrees.Select(m => m.Nom))); a.MoveNext();) yield return null;
            ScenarioAccueil.MontrerLInfobulle(cabinet, Fanion(cabinet, rangee.Montrees[0])); for (var f = Finir("les alertes"); f.MoveNext();) yield return f.Current;
        }

        [ScenarioDeCapture(GROUPE, "3-lieu", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator Lieu(Camera camera)
        {
            var (carte, cabinet, _) = ScenarioAccueil.Lire(); Infobulle.Cacher(cabinet.Ecran.Toile); var alerte = cabinet.Ecran.Alertes.Montrees.FirstOrDefault(a => !SANS_TERRE.Contains(a.Sorte) && a.Cas[0].CellId != null && a.Cas[0].Vers == null) ?? throw Faux("aucune alerte n'a de terre");
            long cellule = alerte.Cas[0].CellId.Value; GestesDeCapture.CliquerAuPointeur(carte.camera, Fanion(cabinet, alerte)); var lecture = cabinet.LectureDeLaProvince;
            for (var a = AttentesDeCapture.Jusqua(() => cabinet.Volet.Montree == cabinet.Province.Page && lecture.Montree?.CellId == cellule, () => "« " + alerte.Nom + " » ne mène pas à la terre " + cellule + " : " + lecture.Absence); a.MoveNext();) yield return null;
            for (var f = Finir("la terre en danger"); f.MoveNext();) yield return f.Current;
        }

        [ScenarioDeCapture(GROUPE, "4-offre", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator Offre(Camera camera)
        {
            var (carte, cabinet, _) = ScenarioAccueil.Lire(); var alerte = cabinet.Ecran.Alertes.Montrees.FirstOrDefault(a => a.Sorte == OFFRE) ?? throw Faux("l'offre de paix n'a pas d'alerte"); GestesDeCapture.CliquerAuPointeur(carte.camera, Fanion(cabinet, alerte)); yield return null;
            if (cabinet.Ecran.Fenetre.Cle != alerte.Cas[0].Vers.Quoi) throw Faux("« " + alerte.Nom + " » ouvre « " + cabinet.Ecran.Fenetre.Cle + " »"); for (var f = Finir("l'offre de paix"); f.MoveNext();) yield return f.Current;
        }

        [ScenarioDeCapture(GROUPE, "5-paix", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator Paix(Camera camera)
        {
            var (_, cabinet, _) = ScenarioAccueil.Lire(); string offre = cabinet.Ecran.Fenetre.Cle; var guerres = Etat().Guerres.Select(g => g.Identifiant).ToArray(); int treves = Etat().Treves.Count(); for (var o = Ordonner(cabinet.Ecran.Fenetre.Cadre, "Accepter la paix"); o.MoveNext();) yield return o.Current; for (var p = Passer(1); p.MoveNext();) yield return p.Current;
            for (var a = AttentesDeCapture.Jusqua(() => Etat().Treves.Count() > treves && Etat().Guerres.Count() < guerres.Length && Etat().Decisions?.De(offre) == null, () => "la paix acceptée ne finit pas la guerre"); a.MoveNext();) yield return null;
            for (var p = Page(PagesDuPays.DIPLOMATIE, PagesDuPays.AFFAIRES); p.MoveNext();) yield return p.Current;
        }

        // Vrai quand aucune décision n'est ouverte. Une décision tranchée laisse la suivante s'ouvrir d'elle-même : remise à plus tard, celle-ci attend parmi les alertes.
        static bool RienNEstOuvert(FenetreAChoix fenetre, string tranchee) { if (fenetre.Ouverte && fenetre.Cle != tranchee) Cliquer(Bouton(fenetre.Cadre, FenetreAChoix.PLUS_TARD)); return !fenetre.Ouverte; }

        static RectTransform Fanion(CabinetDeCarte cabinet, AlerteLue a) => (RectTransform)cabinet.Ecran.Alertes.Cadre.Find(a.Nom) ?? throw Faux("l'alerte « " + a.Nom + " » n'a pas de fanion");

        // La première maison en guerre à qui une paix est proposée et qu'un événement attend, telle que le monde la dit ; nulle s'il n'y en a pas ce jour-là.
        static string Presse(int port)
        {
            using (var affaires = new ClientAffaires(port, DELAI)) using (var pages = new ClientPage(port, DELAI))
            {
                var lues = affaires.Lire(); if (!lues.Presente) throw Faux("/guerres ne se lit pas : " + lues.Absence);
                foreach (string maison in lues.Donnees.Guerres.SelectMany(g => new[] { g.Agresseur, g.Defenseur }).Distinct()) { var d = pages.LireDecisions(maison); if (!d.Presente) throw Faux("/decisions ne se lit pas : " + d.Absence); if (new[] { EVENEMENT, OFFRE }.All(s => d.Donnees.Decisions.Any(x => x.Cle.StartsWith(s + ":", StringComparison.Ordinal)))) return maison; }
                return null;
            }
        }
    }
}
