using System;
using System.Collections;
using System.Linq;
using System.Threading.Tasks;
using Forge.Interface;
using Forge.Montagne;
using Forge.Pont;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.LowLevel;
using UnityEngine.SceneManagement;

namespace ForgeLocal3D.Captures
{
    // Le feu, puis le plan de Chambéry, à la souris et contre le vrai service. La souris d'épreuve est celle de `chambery-batir`. Le service se lance peu avant qu'un feu ne prenne.
    //   1-alerte     un feu prend pendant que la ville est à l'écran : l'annonce le dit, son fanion reste sous le bandeau ; un clic mène à la maison et l'entoure ;
    //   2-eau        un clic droit range l'alerte. « Voir le plan » : chaque maison a la couleur du mot de son puits, compté comme le monde le compte ; un clic
    //                sur l'une d'elles dit le sien ;
    //   3-puits      « Construire », une parcelle libre, « Puits » : qui y boirait, et ce que toute la ville y gagnerait ;
    //   4-creuse     « Creuser » : le puits se creuse, ses voisins y boivent, et le plan promet moins de morts ;
    //   5-ruine      la maison qui a brûlé : un clic dit depuis quand, ce que vaut sa place, et ce qu'il faut pour la relever.
    // Chaque scénario compare ce qu'il photographie à une lecture neuve du monde, et échoue sinon.
    static class ScenarioPlanDeChambery
    {
        const string SAVOIE = "grande-12", INCENDIE = "incendie"; const long CHAMBERY = 10433;
        const int JOUR = 8, AU_PLUS = 40; // le jour où le service se lance ; les jours où l'on attend un feu
        static int lot = -1; static QuartiersLus depart; static DevisDeChantier promis;
        static InvalidOperationException Faux(string raison) => new InvalidOperationException("chambery-plan : " + raison);

        [ScenarioDeCapture("chambery-plan", "1-alerte", Largeur = 1920, Hauteur = 1080, Ticks = JOUR)]
        static IEnumerator Alerte(Camera camera)
        {
            InputSystem.settings.backgroundBehavior = InputSettings.BackgroundBehavior.IgnoreFocus; InputSystem.settings.editorInputBehaviorInPlayMode = InputSettings.EditorInputBehaviorInPlayMode.AllDeviceInputAlwaysGoesToGameView; // une épreuve sans fenêtre n'a jamais le focus
            GestesDeCapture.Deposer(PanneauLieu.DEFAULT_SERVICE_PORT, "{\"type\":\"choisir_depart\",\"maison\":\"" + SAVOIE + "\"}"); var e = ScenarioBatirChambery.Jouer(PanneauLieu.DEFAULT_SERVICE_PORT, 1); while (e.MoveNext()) yield return null;
            SceneManager.LoadScene(CiteDeMontagne.SCENE); yield return null; e = ScenarioChambery.Dressee(); while (e.MoveNext()) yield return null;
            var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); var poste = cite.GetComponent<PosteDeLaCite>(); var alertes = poste.Ecran.Alertes; for (var a = AttentesDeCapture.Jusqua(() => poste.Plan != null && !poste.Voilee && poste.Ecran.Etat.Alertes != null, () => "l'écran de la ville ne s'ouvre pas"); a.MoveNext();) yield return null; if (alertes.Montrees.Any(a => a.Sorte == INCENDIE)) throw Faux("un feu a déjà pris : l'épreuve n'a rien à montrer");

            // Le monde avance d'un jour à la fois, jusqu'à ce qu'un feu prenne sous les yeux du joueur.
            AvisLu servi = null; for (int j = 0; j < AU_PLUS && servi == null; j++) { e = ScenarioBatirChambery.Jouer(cite.port, 1); while (e.MoveNext()) yield return null; e = ScenarioBatirChambery.Suivre(cite); while (e.MoveNext()) yield return null; servi = cite.Etat.Avis.FirstOrDefault(a => a.Sorte == ClientQuartiers.FEU); } if (servi == null) throw Faux("aucun feu ne prend en " + AU_PLUS + " jours : l'épreuve n'a rien à montrer");

            // L'alerte est celle que le monde sert, avec sa rue : elle s'annonce, et son fanion la garde.
            string annonce = null; for (var a = AttentesDeCapture.Jusqua(() => { annonce = alertes.AnnonceEcrite ?? annonce; return annonce != null && alertes.Montrees.Any(x => x.Sorte == INCENDIE); }, () => "le feu ne s'annonce pas : « " + annonce + " », " + string.Join(", ", alertes.Montrees.Select(x => x.Nom))); a.MoveNext();) yield return null;
            var alerte = alertes.Montrees.Single(a => a.Sorte == INCENDIE); var cas = alerte.Cas.FirstOrDefault(c => c.CellId == CHAMBERY && c.Depuis == servi.Tick) ?? throw Faux("l'alerte ne porte pas le feu du jour " + servi.Tick); var fanion = Fanion(poste, alerte); string bulle = fanion.GetComponent<Infobulle>().Phrase;
            if (annonce != alerte.Nom || !cas.Dit.Contains(servi.Nom) || !bulle.Contains(cas.Dit)) throw Faux("l'alerte dit « " + annonce + " », « " + bulle + " » ; le feu a pris « " + servi.Nom + " »");

            // Un clic sur son fanion mène à la maison, et l'entoure.
            var avant = ville.vue.transform.position; e = ScenarioBatirChambery.Cliquer(ScenarioBatirChambery.Milieu(fanion)); while (e.MoveNext()) yield return null; for (var a = AttentesDeCapture.Jusqua(() => (ville.vue.transform.position - avant).magnitude > 1, () => "le fanion ne mène nulle part"); a.MoveNext();) yield return null;
            var photo = ScenarioChambery.Montrer(ville); while (photo.MoveNext()) yield return null; foreach (int brule in servi.Lots) { var l = cite.Site.Lots[brule]; var ou = ville.vue.WorldToViewportPoint(ScenarioBatirChambery.Sol(cite, l.A + l.Vers * (l.Largeur / 2) + l.VersLeFond * (l.Profondeur / 2))); if (ou.z <= 0 || !ScenarioBatirChambery.AuJour(ou)) throw Faux("l'alerte mène à côté du lot " + brule + " : " + ou); var montre = cite.Viser(ville.vue.ViewportPointToRay(ou), null); if (montre != (ClientCite.MAISON, brule)) throw Faux("devant la maison brûlée du lot " + brule + ", on voit " + montre); }
            Debug.Log("CAPTURE chambery-plan : jour " + cite.Etat.Tick + ", « " + annonce + " », « " + bulle.Replace("\n", " / ") + " », lots " + string.Join(", ", servi.Lots)); yield return ville.vue;
        }
        static RectTransform Fanion(PosteDeLaCite poste, AlerteLue a) => (RectTransform)poste.Ecran.Alertes.Cadre.Find(a.Nom) ?? throw Faux("l'alerte « " + a.Nom + " » n'a pas de fanion");

        [ScenarioDeCapture("chambery-plan", "2-eau", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Eau(Camera camera)
        {
            var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); var poste = cite.GetComponent<PosteDeLaCite>(); ScenarioBatirChambery.Revenir(ville); yield return null; var alertes = poste.Ecran.Alertes; var feu = alertes.Montrees.FirstOrDefault(a => a.Sorte == INCENDIE) ?? throw Faux("l'alerte s'efface avant d'être rangée");
            var e = ScenarioBatirChambery.Cliquer(ScenarioBatirChambery.Milieu(Fanion(poste, feu)), MouseButton.Right); while (e.MoveNext()) yield return null; if (alertes.Montrees.Any(a => a.Sorte == INCENDIE)) throw Faux("un clic droit ne range pas l'alerte « " + feu.Nom + " »");
            e = ScenarioBatirChambery.Presser(poste, BarreDeLaCite.PLAN); while (e.MoveNext()) yield return null; if (poste.Volet.Montree?.Nom != PagesDeLaVille.PLAN || PagesDeLaVille.VueDe(poste.Volet.OngletMontre) != ClientQuartiers.EAU) throw Faux("le plan ne s'ouvre pas sur l'eau"); e = AJour(poste); while (e.MoveNext()) yield return null; depart = Lus(cite); Juste(poste, depart);

            // Un clic sur une maison dont l'eau est la pire : son mot est celui du monde.
            int k = Rang(depart, ClientQuartiers.EAU); var elle = depart.Maisons.Values.Where(m => m.Classes[k] == ClientQuartiers.MOTS - 1 && cite.MaisonSur(m.Lot) != null).OrderBy(m => m.Lot).FirstOrDefault() ?? throw Faux("aucune eau n'est infecte : l'épreuve n'a rien à montrer");
            ScenarioBatirChambery.Viser(cite, ville, cite.Site.Lots[elle.Lot]); for (int i = 0; i < 4; i++) yield return null; var b = cite.Maisons[elle.Lot]; var emprise = b.maison.emprise; var toit = b.objet.transform.TransformPoint(new Vector3((emprise.x + emprise.z) / 2, (b.maison.hauteurDuMur + b.maison.hauteurDuFaite) / 2, (emprise.y + emprise.w) / 2));
            e = ScenarioBatirChambery.Cliquer(ville.vue.WorldToScreenPoint(toit)); while (e.MoveNext()) yield return null; string mot = depart.Vues[k].Mots[elle.Classes[k]], quoi = cite.Etat.Usages[cite.MaisonSur(elle.Lot).Usage]; for (var a = AttentesDeCapture.Jusqua(() => poste.Etat.Jugee == elle.Lot && ScenarioChambery.Rangees(poste).Any(x => x.nom == quoi && x.dits.Contains(mot)), () => "le clic sur la maison " + elle.Lot + " ne dit pas « " + mot + " » : « " + ScenarioChambery.Ecrit(poste) + " »"); a.MoveNext();) yield return null;
            ville.vue.GetComponent<CameraDeLaCite>().Aller(new Vector3(50, 0, 0), 8, 34, 390, true); for (int i = 0; i < 4; i++) yield return null;
            foreach (string eau in depart.Points.Where(p => p.Classe == ClientQuartiers.MOTS - 1).Select(p => p.Nom)) if (!poste.Reperes.Etiquettes.Any(t => t.StartsWith(eau, StringComparison.Ordinal))) throw Faux("« " + eau + " » n'a pas son étiquette : " + string.Join(" | ", poste.Reperes.Etiquettes).Replace("\n", ", "));
            Debug.Log("CAPTURE chambery-plan : jour " + depart.Tick + ", « " + ScenarioChambery.Ecrit(poste) + " »"); var photo = ScenarioChambery.Montrer(ville); while (photo.MoveNext()) yield return null; yield return ville.vue;
        }

        [ScenarioDeCapture("chambery-plan", "3-puits", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Puits(Camera camera)
        {
            var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); var poste = cite.GetComponent<PosteDeLaCite>(); ScenarioBatirChambery.Revenir(ville); yield return null; var e = ScenarioBatirChambery.Presser(poste, BarreDeLaCite.BATIR); while (e.MoveNext()) yield return null; if (!poste.Construit) throw Faux("le mode construction ne s'ouvre pas");
            var libres = cite.Site.Lots.Where(l => l.Quartier == "bourg" && cite.Libre(l) && cite.RuineSur(l.Rang) == null).ToList(); var devis = libres.Where((_, i) => i % 4 == 0).Select(l => (l, d: Deviser(cite, l.Rang))).Where(x => x.d.Refus == null).ToList(); if (devis.Count == 0) throw Faux("le monde refuse un puits sur les " + libres.Count + " parcelles libres du bourg");
            LotDuSite place; (place, promis) = devis.OrderBy(x => x.d.Endroit.Apres.Morts - x.d.Endroit.Avant.Morts).First(); lot = place.Rang; if (promis.Endroit.Apres.Morts > promis.Endroit.Avant.Morts - 1) throw Faux("aucun puits n'épargnerait personne");

            // Un clic sur la parcelle, « Puits », « Cette place » : le volet dit ce que le monde répond de cette place-là.
            ScenarioBatirChambery.Viser(cite, ville, place); for (int i = 0; i < 4; i++) yield return null; e = ScenarioBatirChambery.Cliquer(ville.vue.WorldToScreenPoint(ScenarioBatirChambery.Sol(cite, place.A + place.Vers * (place.Largeur / 2) + place.VersLeFond * (place.Profondeur / 2)))); while (e.MoveNext()) yield return null;
            if (poste.Etat.Cible != (ClientCite.MAISON, lot)) throw Faux("le clic sur la parcelle " + lot + " choisit " + poste.Etat.Cible); e = ScenarioBatirChambery.Presser(poste, cite.Etat.Usages[ClientCite.PUITS], poste.Volet.Cadre); while (e.MoveNext()) yield return null; e = ScenarioBatirChambery.Onglet(poste, PagesDeLaVille.PLACE); while (e.MoveNext()) yield return null;
            string dit = MotsDuPlan.DireLEndroit(promis.Endroit); for (var a = AttentesDeCapture.Jusqua(() => { string ecrit = ScenarioChambery.Ecrit(poste); return dit.Split('\n').All(ecrit.Contains); }, () => "le volet ne dit pas « " + dit + " » : « " + ScenarioChambery.Ecrit(poste) + " »"); a.MoveNext();) yield return null;
            Debug.Log("CAPTURE chambery-plan : lot " + lot + " sur " + devis.Count + " places, « " + dit.Replace("\n", " / ") + " »"); var photo = ScenarioChambery.Montrer(ville); while (photo.MoveNext()) yield return null; yield return ville.vue;
        }

        [ScenarioDeCapture("chambery-plan", "4-creuse", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Creuse(Camera camera)
        {
            var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); var poste = cite.GetComponent<PosteDeLaCite>(); ScenarioBatirChambery.Revenir(ville); if (lot < 0) throw Faux("aucune parcelle n'a été choisie"); yield return null;
            var e = ScenarioBatirChambery.Onglet(poste, PagesDeLaVille.TRAVAUX); while (e.MoveNext()) yield return null; e = ScenarioBatirChambery.Commander(cite, poste, MotsDesTravaux.CREUSER); while (e.MoveNext()) yield return null; for (int j = 0; j < 40 && !cite.Etat.Puits.Contains(lot); j++) { e = ScenarioBatirChambery.Jouer(cite.port, 1); while (e.MoveNext()) yield return null; e = ScenarioBatirChambery.Suivre(cite); while (e.MoveNext()) yield return null; }
            if (!cite.Etat.Puits.Contains(lot)) throw Faux("le puits ne se creuse pas"); e = ScenarioBatirChambery.Presser(poste, BarreDeLaCite.PLAN); while (e.MoveNext()) yield return null; if (poste.Construit || poste.Volet.Montree?.Nom != PagesDeLaVille.PLAN) throw Faux("le plan ne prend pas la place des travaux"); e = AJour(poste); while (e.MoveNext()) yield return null;

            // Ce que le devis promettait est là : ses voisins y boivent, et le plan promet moins de morts.
            var l = Lus(cite); Juste(poste, l); var neuf = l.Points.SingleOrDefault(p => p.Lot == lot) ?? throw Faux("le plan ne connaît pas le nouveau puits"); var dit = promis.Endroit.Points.Single(p => p.Lot == lot);
            if (Math.Abs(neuf.Habitants - dit.Habitants) > dit.Habitants * 0.05) throw Faux("le devis promettait " + dit.Habitants + " habitants au puits, ils sont " + neuf.Habitants); if (!(l.Attendu.Morts < depart.Attendu.Morts - 1)) throw Faux("le puits n'épargne personne : " + depart.Attendu.Morts + " puis " + l.Attendu.Morts + " morts promis");
            var ou = cite.Site.Lots[lot]; ville.vue.GetComponent<CameraDeLaCite>().Aller(new Vector3(ou.A.x, 0, ou.A.y), 8, 32, 130, true); for (int i = 0; i < 4; i++) yield return null; if (!poste.Reperes.Etiquettes.Any(t => t.StartsWith(neuf.Nom, StringComparison.Ordinal))) throw Faux("le nouveau puits n'a pas son étiquette");
            Debug.Log("CAPTURE chambery-plan : jour " + l.Tick + ", « " + neuf.Nom + " » au lot " + lot + ", " + neuf.Mot + ", " + neuf.Habitants + " habitants ; " + depart.Attendu.Morts.ToString("0") + " puis " + l.Attendu.Morts.ToString("0") + " morts promis en " + l.Ans + " ans"); var photo = ScenarioChambery.Montrer(ville); while (photo.MoveNext()) yield return null; yield return ville.vue;
        }

        [ScenarioDeCapture("chambery-plan", "5-ruine", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Ruine(Camera camera)
        {
            var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); var poste = cite.GetComponent<PosteDeLaCite>(); ScenarioBatirChambery.Revenir(ville); yield return null; var e = ScenarioBatirChambery.Presser(poste, BarreDeLaCite.PLAN); while (e.MoveNext()) yield return null; if (poste.Volet.Montree != null) throw Faux("le plan reste ouvert");
            var brulee = cite.Etat.Ruines.FirstOrDefault() ?? throw Faux("aucune maison n'a brûlé : l'épreuve n'a rien à montrer"); if (cite.MaisonSur(brulee.Lot) != null || cite.RuineSur(brulee.Lot) == null) throw Faux("la maison brûlée du lot " + brulee.Lot + " est encore debout"); var l = cite.Site.Lots[brulee.Lot]; var m = l.A + l.Vers * (l.Largeur / 2) + l.VersLeFond * 3;

            // On cherche d'où la voir : le clic doit tomber sur elle, pas sur la maison d'en face.
            var oeil = ville.vue.GetComponent<CameraDeLaCite>(); var sol = ScenarioBatirChambery.Sol(cite, m); bool vue = false;
            foreach (int penche in new[] { 44, 56, 70 }) for (int cap = 0; cap < 360 && !vue; cap += 30) { oeil.Aller(new Vector3(m.x, 0, m.y), cap, penche, 34, true); for (int i = 0; i < 3; i++) yield return null; var de = ville.vue.transform.position; vue = cite.Viser(new Ray(de, (sol - de).normalized), sol) == (ClientCite.MAISON, brulee.Lot); }
            if (!vue) throw Faux("la ruine ne se voit de nulle part");
            e = ScenarioBatirChambery.Cliquer(ville.vue.WorldToScreenPoint(sol)); while (e.MoveNext()) yield return null; if (poste.Etat.Cible != (ClientCite.MAISON, brulee.Lot)) throw Faux("le clic sur la ruine " + brulee.Lot + " choisit " + poste.Etat.Cible);
            string depuis = "Brûlée " + MotsDesTravaux.IlYA(brulee.IlYAJours); for (var a = AttentesDeCapture.Jusqua(() => ScenarioChambery.Rangees(poste).Any(x => x.nom == depuis) && ScenarioBatirChambery.Prete(poste, MotsDesTravaux.RELEVER), () => "sa page ne dit pas « " + depuis + " », ou ne s'offre pas à relever : « " + ScenarioChambery.Ecrit(poste) + " »"); a.MoveNext();) yield return null;

            // Ce que vaut sa place une fois relevée ; puis la page revient à ce qu'il faut pour la relever.
            e = ScenarioBatirChambery.Onglet(poste, PagesDeLaVille.PLACE); while (e.MoveNext()) yield return null; if (!ScenarioChambery.Ecrit(poste).Contains("Une fois les travaux finis")) throw Faux("sa page ne dit pas ce que vaut sa place : « " + ScenarioChambery.Ecrit(poste) + " »"); e = ScenarioBatirChambery.Onglet(poste, PagesDeLaVille.TRAVAUX); while (e.MoveNext()) yield return null;
            Debug.Log("CAPTURE chambery-plan : jour " + cite.Etat.Tick + ", ruine du lot " + brulee.Lot + ", « " + ScenarioChambery.Ecrit(poste) + " »"); var photo = ScenarioChambery.Montrer(ville); while (photo.MoveNext()) yield return null; yield return ville.vue;
        }

        // ---------- Le plan ----------

        static T Lire<T>(Func<Lecture<T>> quoi) where T : class { var l = Task.Run(quoi).GetAwaiter().GetResult(); return l.Presente ? l.Donnees : throw Faux(l.Absence); }
        static QuartiersLus Lus(CiteDeMontagne cite) { int port = cite.port; return Lire(() => { using (var c = new ClientQuartiers(port, TimeSpan.FromSeconds(20))) return c.Lire(CHAMBERY); }); }
        static DevisDeChantier Deviser(CiteDeMontagne cite, int rang) { int port = cite.port; return Lire(() => { using (var c = new ClientCite(port, TimeSpan.FromSeconds(20))) return c.Deviser(CHAMBERY, SAVOIE, ClientCite.MAISON, rang, ClientCite.PUITS); }); }
        static int Rang(QuartiersLus l, string vue) => l.Vues.FindIndex(v => v.Vue == vue);
        static IEnumerator AJour(PosteDeLaCite poste) { for (var a = AttentesDeCapture.Jusqua(() => poste.AJour, () => "le plan ne suit pas le monde : « " + ScenarioChambery.Ecrit(poste) + " »"); a.MoveNext();) yield return null; yield return null; yield return null; }

        // La vue ouverte compte les maisons comme le monde, et dit ce que le plan promet.
        static void Juste(PosteDeLaCite poste, QuartiersLus l)
        {
            int k = Rang(l, PagesDeLaVille.VueDe(poste.Volet.OngletMontre)); var rangees = ScenarioChambery.Rangees(poste);
            for (int c = 0; c < ClientQuartiers.MOTS; c++) { string mot = l.Vues[k].Mots[c], compte = MotsDuLivre.Compter(l.Maisons.Values.Count(m => m.Classes[k] == c), "maison", "maisons"); if (!rangees.Any(x => x.nom == mot && x.dits.Contains(compte))) throw Faux("la vue ne dit pas « " + mot + " : " + compte + " » : « " + ScenarioChambery.Ecrit(poste) + " »"); }
            if (ScenarioChambery.Tait(poste, MotsDuLivre.DesPromesses(l.Attendu)) is string faute) throw Faux("la vue ne dit pas ce que le plan promet : " + faute);
        }
    }
}
