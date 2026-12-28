using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using Forge.Montagne;
using Forge.Pont;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.LowLevel;
using UnityEngine.SceneManagement;
using UnityEngine.UI;

namespace ForgeLocal3D.Captures
{
    // Bâtir à Chambéry, à la souris et contre le vrai service : une souris d'épreuve se déplace, presse et relâche, et l'écran répond
    // comme au joueur.
    //   1-parcelle     « Construire », un clic sur une parcelle libre, « Logis », « Bâtir » : le chantier s'ouvre, sa charpente se lève ;
    //   2-maison       la maison de bois est debout ;
    //   3-colombages   un clic sur elle, « Améliorer » : la vieille tombe, la maison à colombages prend sa place ;
    //   4-pierre       encore : la maison de pierre et d'ardoise ;
    //   5-chantier     un clic sur le château, « Agrandir » : ses murs montent dans leurs échafaudages ;
    //   6-chateau      l'enceinte du château est fermée ;
    // Puis le monde avance sans que la ville le relise, et elle le rejoint d'un coup :
    //   7-saut-chateau   le château a gagné une étape, et rien d'autre n'a changé ;
    //   8-saut-maison    une maison qui montait à l'écran s'est achevée, puis s'est remise en chantier ;
    //   9-saut-vieille   une maison debout a cédé la place à la charpente de la suivante.
    // Chaque scénario compare ce qu'il photographie à une lecture neuve de `/cite`, et échoue sinon.
    static class ScenarioBatirChambery
    {
        const string SAVOIE = "grande-12"; const long CHAMBERY = 10433;
        const int AVANT_DE_BATIR = 40; // les jours qu'il faut au grenier pour se garnir
        static int lot = -1, autre = -1;
        static InvalidOperationException Faux(string raison) => new InvalidOperationException("chambery-batir : " + raison);

        [ScenarioDeCapture("chambery-batir", "1-parcelle", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Parcelle(Camera camera)
        {
            InputSystem.settings.backgroundBehavior = InputSettings.BackgroundBehavior.IgnoreFocus; InputSystem.settings.editorInputBehaviorInPlayMode = InputSettings.EditorInputBehaviorInPlayMode.AllDeviceInputAlwaysGoesToGameView; // une épreuve sans fenêtre n'a jamais le focus
            GestesDeCapture.Deposer(PanneauLieu.DEFAULT_SERVICE_PORT, "{\"type\":\"choisir_depart\",\"maison\":\"" + SAVOIE + "\"}"); var jours = Jouer(PanneauLieu.DEFAULT_SERVICE_PORT, AVANT_DE_BATIR); while (jours.MoveNext()) yield return null;
            SceneManager.LoadScene(CiteDeMontagne.SCENE); yield return null; var e = ScenarioChambery.Dressee(); while (e.MoveNext()) yield return null;
            var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); var poste = cite.GetComponent<PosteDeLaCite>(); for (var a = AttentesDeCapture.Jusqua(() => poste.Plan != null && !poste.Voilee, () => "l'écran de la ville ne s'ouvre pas"); a.MoveNext();) yield return null;
            if (cite.Etat.Joueur != SAVOIE || cite.Etat.Chantiers.Count > 0) throw Faux("la ville n'est pas au joueur, ou bâtit déjà");
            var geste = Presser(poste, BarreDeLaCite.BATIR); while (geste.MoveNext()) yield return null; if (!poste.Construit) throw Faux("le mode construction ne s'ouvre pas");

            // Une parcelle libre de la ville close, où le sol se voit : la plus grande de celles qui peuvent porter deux étages.
            var l = cite.Site.Lots.Where(x => cite.Libre(x) && x.Quartier == "bourg" && x.Etages == 2 && x.Usage != "etable").OrderByDescending(x => x.Largeur * x.Fond).First(); lot = l.Rang;
            Viser(cite, ville, l); for (int i = 0; i < 4; i++) yield return null;
            geste = Cliquer(ville.vue.WorldToScreenPoint(Sol(cite, l.A + l.Vers * (l.Largeur / 2) + l.VersLeFond * (l.Profondeur / 2)))); while (geste.MoveNext()) yield return null;
            if (poste.Etat.Cible is not ("maison", int vise) || vise != lot) throw Faux("le clic sur la parcelle " + lot + " choisit " + poste.Etat.Cible);
            geste = Presser(poste, cite.Etat.Usages["logis"]); while (geste.MoveNext()) yield return null; geste = Commander(cite, poste, MotsDesTravaux.BATIR); while (geste.MoveNext()) yield return null;
            var c = Lue(cite); if (!c.Promis.Contains(("maison", lot))) throw Faux("le monde n'a pas reçu l'ordre");

            // La charpente se lève : le monde avance d'un jour à la fois, et le décor suit.
            for (int j = 0; j < 40 && !(cite.Chantiers.FirstOrDefault()?.Etapes[1].Monte > 0.5); j++) { jours = Jouer(cite.port, 1); while (jours.MoveNext()) yield return null; geste = Suivre(cite); while (geste.MoveNext()) yield return null; }
            var o = cite.Chantiers.Single(); if (o.Lot != lot || o.Usage != "logis" || o.Vers != 1 || o.Etapes[0].Monte < 1) throw Faux("le chantier montré n'est pas celui qu'on a ordonné : " + o.Ouvrage + " " + o.Lot + " " + o.Usage);
            if (Compter(ville, "Chantier " + lot + " ") < 4) throw Faux("le chantier ne se voit pas"); if (cite.Libre(cite.Site.Lots[lot])) throw Faux("la parcelle se dit encore libre");
            Debug.Log("CAPTURE chambery-batir : parcelle " + lot + ", " + o.EtapeDite + " montée à " + o.Etapes[1].Monte.ToString("P0") + " au jour " + cite.Etat.Tick + " ; « " + ScenarioChambery.Ecrit(poste) + " »");
            var m = ScenarioChambery.Montrer(ville); while (m.MoveNext()) yield return null; yield return ville.vue;
        }

        [ScenarioDeCapture("chambery-batir", "2-maison", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Maison(Camera camera) => Achever(1);
        [ScenarioDeCapture("chambery-batir", "3-colombages", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Colombages(Camera camera) => Ameliorer(2);
        [ScenarioDeCapture("chambery-batir", "4-pierre", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Pierre(Camera camera) => Ameliorer(3);

        // Attend la fin du chantier de la maison, et la juge contre le monde.
        static IEnumerator Achever(int niveau)
        {
            var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); Revenir(ville); if (lot < 0) throw Faux("aucune maison n'a été ordonnée");
            for (int j = 0; j < 40 && cite.Chantiers.Any(); j++) { var jours = Jouer(cite.port, 3); while (jours.MoveNext()) yield return null; var s = Suivre(cite); while (s.MoveNext()) yield return null; }
            var servie = Lue(cite).Maisons.SingleOrDefault(x => x.Lot == lot) ?? throw Faux("le monde ne compte pas la maison " + lot); var debout = cite.MaisonSur(lot) ?? throw Faux("la maison " + lot + " n'est pas debout");
            if (servie.Niveau != niveau || debout.Niveau != niveau || debout.Usage != "logis" || debout.Etages != servie.Etages) throw Faux("maison de niveau " + debout.Niveau + " montrée, de niveau " + servie.Niveau + " servie, " + niveau + " attendu");
            if (!cite.Maisons.TryGetValue(lot, out var b) || !b.objet.activeInHierarchy || Compter(ville, "Chantier ") > 0) throw Faux("la maison achevée ne se voit pas, ou son chantier reste");
            var poste = cite.GetComponent<PosteDeLaCite>(); for (var a = AttentesDeCapture.Jusqua(() => ScenarioChambery.Rangees(poste).Any(x => x.nom == cite.Etat.Niveaux[niveau - 1]), () => "sa page dit « " + ScenarioChambery.Ecrit(poste) + " »"); a.MoveNext();) yield return null;
            Debug.Log("CAPTURE chambery-batir : maison " + lot + " de niveau " + niveau + ", " + debout.Etages + " étages, au jour " + cite.Etat.Tick + " ; grenier " + cite.Etat.GrenierKg.ToString("0") + " kg");
            var m = ScenarioChambery.Montrer(ville); while (m.MoveNext()) yield return null; Descendus(cite); yield return ville.vue;
        }

        // Clique la maison, presse « Améliorer », et suit le chantier jusqu'au bout.
        static IEnumerator Ameliorer(int niveau)
        {
            var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); var poste = cite.GetComponent<PosteDeLaCite>(); Revenir(ville); poste.Retenir(null); yield return null;
            var b = cite.Maisons[lot]; geste(b, out Vector3 pignon); var clic = Cliquer(ville.vue.WorldToScreenPoint(pignon)); while (clic.MoveNext()) yield return null;
            if (poste.Etat.Cible is not ("maison", int vise) || vise != lot) throw Faux("le clic sur la maison " + lot + " choisit " + poste.Etat.Cible);
            clic = Commander(cite, poste, MotsDesTravaux.AMELIORER); while (clic.MoveNext()) yield return null;
            bool tombee = false; for (int j = 0; j < 40 && !tombee; j++) { var jours = Jouer(cite.port, 1); while (jours.MoveNext()) yield return null; var s = Suivre(cite); while (s.MoveNext()) yield return null; tombee = cite.Chantiers.Any() && cite.MaisonSur(lot) == null; }
            if (!tombee || Compter(ville, "Chantier " + lot + " ") < 4) throw Faux("la vieille maison ne cède pas la place à la neuve");
            var fin = Achever(niveau); while (fin.MoveNext()) yield return fin.Current;
            static void geste(Batiment m, out Vector3 ou) { var e = m.maison.emprise; ou = m.objet.transform.TransformPoint(new Vector3((e.x + e.z) / 2, m.maison.hauteurDuMur * 0.8f, e.y)); }
        }

        [ScenarioDeCapture("chambery-batir", "5-chantier", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator ChantierDuChateau(Camera camera)
        {
            var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); var poste = cite.GetComponent<PosteDeLaCite>(); Revenir(ville); poste.Retenir(null); if (cite.EtapeDeLaForteresse != 1) throw Faux("le château est déjà à l'étape " + cite.EtapeDeLaForteresse);
            ville.vue.GetComponent<CameraDeLaCite>().Aller(new Vector3(-244, 0, -150), 236, 33, 165, true); for (int i = 0; i < 4; i++) yield return null;
            var tour = ville.Batiments.First(b => b.objet.name.StartsWith("Château tour_carree", StringComparison.Ordinal)); var clic = Cliquer(ville.vue.WorldToScreenPoint(tour.objet.transform.position + Vector3.up * 9)); while (clic.MoveNext()) yield return null;
            if (poste.Etat.Cible != (ClientCite.FORTERESSE, -1)) throw Faux("le clic sur la tour choisit " + poste.Etat.Cible);
            clic = Commander(cite, poste, MotsDesTravaux.AGRANDIR); while (clic.MoveNext()) yield return null;
            for (int j = 0; j < 40 && !(cite.Chantiers.FirstOrDefault()?.Etapes[3].Monte > 0.45); j++) { var jours = Jouer(cite.port, 5); while (jours.MoveNext()) yield return null; var s = Suivre(cite); while (s.MoveNext()) yield return null; }
            var o = cite.Chantiers.Single(); if (o.Ouvrage != ClientCite.FORTERESSE || o.Vers != 2 || Lue(cite).Forteresse != 1) throw Faux("le chantier montré n'est pas celui du château"); if (Compter(ville, "échafaudage", true) < 8) throw Faux("aucun échafaudage autour des murs");
            Debug.Log("CAPTURE chambery-batir : château, " + o.EtapeDite + " montés à " + o.Etapes[3].Monte.ToString("P0") + " au jour " + cite.Etat.Tick + " ; bois sur pied " + cite.Etat.BoisSurPiedKg.ToString("0") + " kg");
            var m = ScenarioChambery.Montrer(ville); while (m.MoveNext()) yield return null; yield return ville.vue;
        }

        [ScenarioDeCapture("chambery-batir", "6-chateau", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Chateau(Camera camera)
        {
            var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); Revenir(ville); int avant = Compter(ville, "Château ") - Compter(ville, "échafaudage", true);
            for (int j = 0; j < 40 && cite.Chantiers.Any(); j++) { var jours = Jouer(cite.port, 6); while (jours.MoveNext()) yield return null; var s = Suivre(cite); while (s.MoveNext()) yield return null; }
            var servie = Lue(cite); if (servie.Forteresse != 2 || cite.EtapeDeLaForteresse != 2) throw Faux("château à l'étape " + cite.EtapeDeLaForteresse + ", servi à l'étape " + servie.Forteresse); if (Compter(ville, "échafaudage", true) > 0) throw Faux("un échafaudage reste debout");
            int pieces = Compter(ville, "Château "), voulues = cite.Site.Ouvrages.Count(g => g.Tient(2)); if (pieces < voulues) throw Faux(pieces + " pièces pour " + voulues + " ouvrages");
            if (!servie.Effets.Any(e => e.Source == ClientCite.FORTERESSE && e.Valeur > 0)) throw Faux("le château agrandi ne change rien au monde");
            Debug.Log("CAPTURE chambery-batir : château à l'étape 2, " + pieces + " pièces, au jour " + servie.Tick + " ; " + string.Join(", ", servie.Effets.Select(e => e.Nom + " " + e.GrandeurDite + " " + e.Valeur.ToString("P1"))));
            var m = ScenarioChambery.Montrer(ville); while (m.MoveNext()) yield return null; Descendus(cite); yield return ville.vue;
        }

        // Le château gagne une étape entre deux lectures. Rien d'autre ne change : c'est l'étape seule qui doit le faire se dresser.
        [ScenarioDeCapture("chambery-batir", "7-saut-chateau", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator SautDuChateau(Camera camera)
        {
            var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); Revenir(ville); cite.GetComponent<PosteDeLaCite>().Retenir(null);
            var o = Suivre(cite); while (o.MoveNext()) yield return null; var avant = cite.Etat; if (avant.Forteresse != 2 || cite.EtapeDeLaForteresse != 2 || avant.Chantiers.Count > 0) throw Faux("le château n'attend pas sa troisième étape : " + avant.Forteresse + ", " + avant.Chantiers.Count + " chantiers");
            o = Sauter(cite, 10, c => c.Forteresse == 3, "le château n'arrive pas à sa troisième étape", ClientCite.Agrandir(SAVOIE, CHAMBERY, ClientCite.FORTERESSE)); while (o.MoveNext()) yield return null;
            var servie = Lue(cite); if (HorsDuChateau(servie) != HorsDuChateau(avant)) throw Faux("autre chose que le château a changé : " + HorsDuChateau(avant) + " puis " + HorsDuChateau(servie)); if (cite.EtapeDeLaForteresse != 2) throw Faux("le décor a relu le monde pendant qu'il était suspendu");
            o = Reprendre(cite); while (o.MoveNext()) yield return null;
            if (cite.EtapeDeLaForteresse != 3 || Compter(ville, "Château tour_ronde") != 6 || Compter(ville, "échafaudage", true) > 0) throw Faux("le château n'a pas rejoint sa troisième étape : " + cite.EtapeDeLaForteresse + ", " + Compter(ville, "Château tour_ronde") + " tours rondes");
            ville.vue.GetComponent<CameraDeLaCite>().Aller(new Vector3(-244, 0, -150), 236, 33, 165, true); Debug.Log("CAPTURE chambery-batir : après un saut du jour " + avant.Tick + " au jour " + cite.Etat.Tick + ", château à l'étape 3");
            var m = ScenarioChambery.Montrer(ville); while (m.MoveNext()) yield return null; yield return ville.vue;
        }
        static string HorsDuChateau(CiteLue c) => "enceinte " + c.Enceinte + ", maisons " + string.Join(" ", c.Maisons.Select(m => m.Lot + ":" + m.Usage + ":" + m.Niveau + ":" + m.Etages)) + ", " + c.Chantiers.Count + " chantiers, " + c.Promis.Count + " promis";

        // Une maison monte à l'écran. Entre deux lectures, elle s'achève, puis la suivante la remplace jusqu'à ses premiers bois : le
        // chantier vu ferme, le nouveau est seul à sa place.
        [ScenarioDeCapture("chambery-batir", "8-saut-maison", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator SautDUneMaison(Camera camera)
        {
            var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); Revenir(ville); var l = cite.Site.Lots.Where(x => cite.Libre(x) && x.Quartier == "bourg" && x.Rang != lot && x.Usage != "etable").OrderByDescending(x => x.Largeur * x.Fond).First(); autre = l.Rang; Viser(cite, ville, l);
            GestesDeCapture.Deposer(cite.port, ClientCite.Batir(SAVOIE, CHAMBERY, autre, "logis")); IEnumerator o;
            for (int j = 0; j < 40 && !(cite.Chantiers.FirstOrDefault()?.Etapes[1].Monte > 0.5); j++) { o = Jouer(cite.port, 1); while (o.MoveNext()) yield return null; o = Suivre(cite); while (o.MoveNext()) yield return null; }
            var vu = cite.Chantiers.Single(); if (vu.Lot != autre || vu.Vers != 1 || !Seul(ville, autre)) throw Faux("le premier chantier ne se voit pas : " + Montants(ville, autre)); long depuis = cite.Etat.Tick;
            o = Sauter(cite, 1, c => c.Chantiers.Count == 0 && c.Maisons.Any(x => x.Lot == autre && x.Niveau == 1), "la maison " + autre + " ne s'achève pas"); while (o.MoveNext()) yield return null;
            o = Sauter(cite, 1, c => c.Chantiers.Count == 1 && c.Chantiers[0].Etapes[1].Part > 0, "la maison " + autre + " ne se remet pas en chantier", ClientCite.Ameliorer(SAVOIE, CHAMBERY, autre)); while (o.MoveNext()) yield return null;
            var suivant = Lue(cite).Chantiers[0]; if (suivant.Lot != autre || suivant.Vers != 2 || suivant.Identifiant == vu.Identifiant) throw Faux("le monde n'a pas ouvert un second chantier sur la maison " + autre); if (cite.Etat.Tick != depuis || cite.Chantiers.Single().Identifiant != vu.Identifiant) throw Faux("le décor a relu le monde pendant qu'il était suspendu");
            o = Reprendre(cite); while (o.MoveNext()) yield return null;
            if (cite.Chantiers.Single().Identifiant != suivant.Identifiant || !Seul(ville, autre)) throw Faux("le chantier fini reste sous le suivant : " + Montants(ville, autre)); if (cite.MaisonSur(autre) != null || cite.Maisons.ContainsKey(autre)) throw Faux("une maison se tient dans le chantier");
            Debug.Log("CAPTURE chambery-batir : après un saut du jour " + depuis + " au jour " + cite.Etat.Tick + ", maison " + autre + " bâtie puis remise en chantier ; " + Montants(ville, autre));
            var m = ScenarioChambery.Montrer(ville); while (m.MoveNext()) yield return null; yield return ville.vue;
        }

        // La maison est debout à l'écran. Entre deux lectures, la charpente de la suivante commence : la vieille n'est plus là.
        [ScenarioDeCapture("chambery-batir", "9-saut-vieille", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator SautDeLaVieille(Camera camera)
        {
            var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); Revenir(ville); if (autre < 0) throw Faux("aucune seconde maison n'a été ordonnée");
            IEnumerator o; for (int j = 0; j < 20 && cite.Chantiers.Any(); j++) { o = Jouer(cite.port, 4); while (o.MoveNext()) yield return null; o = Suivre(cite); while (o.MoveNext()) yield return null; }
            if (cite.Chantiers.Any() || cite.MaisonSur(autre)?.Niveau != 2 || !cite.Maisons.TryGetValue(autre, out var vieille) || !vieille.objet.activeInHierarchy || Compter(ville, "Maison " + autre, exact: true) != 1) throw Faux("la maison améliorée ne se tient pas : " + Compter(ville, "Maison " + autre, exact: true) + " debout"); long depuis = cite.Etat.Tick;
            o = Sauter(cite, 1, c => c.Chantiers.Count == 1 && c.Chantiers[0].Etapes[1].Part > 0, "la charpente de la maison " + autre + " ne commence pas", ClientCite.Ameliorer(SAVOIE, CHAMBERY, autre)); while (o.MoveNext()) yield return null;
            if (cite.Etat.Tick != depuis || !cite.Maisons.ContainsKey(autre)) throw Faux("le décor a relu le monde pendant qu'il était suspendu");
            o = Reprendre(cite); while (o.MoveNext()) yield return null;
            if (cite.Maisons.ContainsKey(autre) || vieille.objet != null && vieille.objet.activeSelf || Compter(ville, "Maison " + autre, exact: true) > 0) throw Faux("la vieille maison " + autre + " reste debout dans le chantier"); if (cite.MaisonSur(autre) != null || !Seul(ville, autre)) throw Faux("le chantier de la maison " + autre + " n'a pas pris sa place : " + Montants(ville, autre));
            Debug.Log("CAPTURE chambery-batir : après un saut du jour " + depuis + " au jour " + cite.Etat.Tick + ", la vieille maison " + autre + " est à terre ; " + Montants(ville, autre));
            var m = ScenarioChambery.Montrer(ville); while (m.MoveNext()) yield return null; yield return ville.vue;
        }

        // Ce qui monte sur un lot, pièce par pièce. Un chantier seul à sa place n'a qu'une ossature, et aucune pièce en double.
        static string[] Pieces(VilleDeMontagne ville, int lot) => ville.Batiments.Where(b => b.objet != null && b.objet.activeSelf && b.objet.name.StartsWith("Chantier " + lot + " ", StringComparison.Ordinal)).Select(b => b.objet.name).OrderBy(n => n, StringComparer.Ordinal).ToArray();
        static string Montants(VilleDeMontagne ville, int lot) => string.Join(", ", Pieces(ville, lot));
        static bool Seul(VilleDeMontagne ville, int lot) { var p = Pieces(ville, lot); return p.Contains("Chantier " + lot + " ossature") && p.Distinct().Count() == p.Length; }

        // La ville ne relit plus le monde : il reçoit les gestes, puis avance de `pas` jours à la fois jusqu'à ce qu'il soit comme voulu.
        static IEnumerator Sauter(CiteDeMontagne cite, int pas, Func<CiteLue, bool> atteint, string sinon, params string[] gestes)
        {
            SaisonDeLaCite.Suspendues = true; foreach (string g in gestes) GestesDeCapture.Deposer(cite.port, g);
            for (int j = 0; j < 60; j++) { var jours = Jouer(cite.port, pas); while (jours.MoveNext()) yield return null; if (atteint(Lue(cite))) yield break; }
            throw Faux(sinon);
        }
        static IEnumerator Reprendre(CiteDeMontagne cite) { SaisonDeLaCite.Suspendues = false; return Suivre(cite); }

        // ---------- La souris, le monde ----------

        static Mouse Souris() => Mouse.current ?? InputSystem.AddDevice<Mouse>();

        // La souris va là, presse, relâche. Rien n'appelle le bouton ni la ville : ils voient passer la souris.
        internal static IEnumerator Cliquer(Vector2 ecran, MouseButton bouton = MouseButton.Left) => Cliquer(() => ecran, bouton);
        // La même, sur ce qui bouge : elle le suit d'image en image.
        internal static IEnumerator Cliquer(Func<Vector2> cible, MouseButton bouton = MouseButton.Left)
        {
            var souris = Souris(); void Etat(bool presse)
            {
                var ecran = cible(); if (ecran.x < 0 || ecran.y < 0 || ecran.x > Screen.width || ecran.y > Screen.height) throw Faux("la souris sortirait de l'écran : " + ecran + " sur " + Screen.width + " × " + Screen.height);
                var e = new MouseState { position = ecran }; InputSystem.QueueStateEvent(souris, presse ? e.WithButton(bouton) : e);
            }
            foreach (bool presse in new[] { false, true, false }) for (int i = 0; i < 3; i++) { Etat(presse); yield return null; }
        }
        // Vrai si un panneau prendrait un clic posé là, avant la ville.
        internal static bool Couvert(Vector2 ecran) { var vus = new List<RaycastResult>(); EventSystem.current.RaycastAll(new PointerEventData(EventSystem.current) { position = ecran }, vus); return vus.Count > 0; }
        // Vrai si l'on verra ce point sur la photo, une page ouverte au volet et les affaires à droite : à cette part de la vue, rien ne le couvre.
        internal static bool AuJour(Vector2 part) => part.x > 0.3f && part.x < 0.84f && part.y > 0.1f && part.y < 0.88f;
        internal static Vector2 Milieu(RectTransform cadre) { Canvas.ForceUpdateCanvases(); var coins = new Vector3[4]; cadre.GetWorldCorners(coins); return (coins[0] + coins[2]) / 2; }

        internal static IEnumerator Presser(PosteDeLaCite poste, string nom, Transform dans = null)
        {
            var bouton = ScenarioChambery.Bouton(poste, nom, dans); if (!bouton.interactable) throw Faux("« " + nom + " » est inactif"); var cadre = (RectTransform)bouton.transform; Derouler(cadre); var clic = Cliquer(Milieu(cadre)); while (clic.MoveNext()) yield return null;
        }
        // Une commande que le volet tient plus haut ou plus bas s'amène sous les yeux, comme le joueur fait défiler sa page.
        static void Derouler(RectTransform cadre)
        {
            Canvas.ForceUpdateCanvases(); var page = cadre.GetComponentInParent<ScrollRect>(); if (page == null || !page.vertical) return; var vue = page.viewport.rect; var b = RectTransformUtility.CalculateRelativeRectTransformBounds(page.viewport, cadre);
            page.content.anchoredPosition += new Vector2(0, b.max.y > vue.yMax ? vue.yMax - b.max.y : b.min.y < vue.yMin ? vue.yMin - b.min.y : 0);
        }

        // Ouvre une page du rail, puis son onglet, et attend qu'elle dise le jour que montre la ville.
        internal static IEnumerator Ouvrir(PosteDeLaCite poste, string page, string onglet = null)
        {
            if (poste.Volet.Montree?.Nom != page) { var clic = Presser(poste, page, poste.Volet.Rail); while (clic.MoveNext()) yield return null; if (poste.Volet.Montree?.Nom != page) throw Faux("la page « " + page + " » ne s'ouvre pas"); }
            var o = Onglet(poste, onglet ?? poste.Volet.OngletMontre.Nom); while (o.MoveNext()) yield return null;
        }
        internal static IEnumerator Onglet(PosteDeLaCite poste, string onglet)
        {
            if (poste.Volet.OngletMontre.Nom != onglet) { var clic = Presser(poste, onglet, poste.Volet.Cadre.Find("Onglets")); while (clic.MoveNext()) yield return null; if (poste.Volet.OngletMontre?.Nom != onglet) throw Faux("l'onglet « " + onglet + " » ne s'ouvre pas"); }
            for (var a = AttentesDeCapture.Jusqua(() => poste.AJour, () => "l'onglet « " + onglet + " » ne suit pas le monde : « " + ScenarioChambery.Ecrit(poste) + " »"); a.MoveNext();) yield return null; yield return null; yield return null;
        }

        // Presse l'ordre de la page ouverte quand le devis le permet, et attend que le monde l'ait reçu.
        internal static IEnumerator Commander(CiteDeMontagne cite, PosteDeLaCite poste, string mot)
        {
            for (var a = AttentesDeCapture.Jusqua(() => Prete(poste, mot), () => "« " + mot + " » ne s'offre pas : « " + ScenarioChambery.Ecrit(poste) + " »"); a.MoveNext();) yield return null;
            var cible = poste.Etat.Cible.Value; var clic = Presser(poste, mot, poste.Volet.Cadre); while (clic.MoveNext()) yield return null;
            for (var a = AttentesDeCapture.Jusqua(() => cite.Promis(cible.ouvrage, cible.lot), () => "l'ordre ne part pas : « " + ScenarioChambery.Ecrit(poste) + " »"); a.MoveNext();) yield return null;
        }
        // Vrai si la page montre cette commande, et qu'elle se presse.
        internal static bool Prete(PosteDeLaCite poste, string mot) => poste.Volet.Cadre.GetComponentsInChildren<Button>().Any(b => b.name == mot && b.interactable);

        internal static IEnumerator Jouer(int port, int jours)
        {
            var tick = AttentesDeCapture.PousserTick(port, jours); for (var a = AttentesDeCapture.Attendre(tick, "le monde n'avance pas"); a.MoveNext();) yield return null;
            if (tick.Result.statut != 200) throw Faux("le monde n'avance pas : " + tick.Result.corps);
        }

        internal static CiteLue Lue(CiteDeMontagne cite)
        {
            int port = cite.port; var l = Task.Run(() => { using (var c = new ClientCite(port, TimeSpan.FromSeconds(20))) return c.Lire(CHAMBERY); }).GetAwaiter().GetResult(); return l.Presente ? l.Donnees : throw Faux(l.Absence);
        }

        // Attend que le décor montre le jour servi, jusqu'à la dernière poutre.
        internal static IEnumerator Suivre(CiteDeMontagne cite)
        {
            long tick = Lue(cite).Tick; cite.Relire(); for (var a = AttentesDeCapture.Jusqua(() => { if (cite.Absence != null) throw Faux(cite.Absence); return cite.Etat.Tick >= tick && cite.Accordee; }, () => "le décor est au jour " + cite.Etat.Tick + ", le monde au jour " + tick); a.MoveNext();) yield return null; Descendus(cite);
        }

        // Un échafaudage tombe avec son chantier : personne ne reste en l'air, là où étaient ses planchers.
        static void Descendus(CiteDeMontagne cite)
        {
            var rues = cite.Rues; if (rues == null || rues.Peuple == null) return; var ouverts = cite.Chantiers.Select(c => (c.Ouvrage, c.Lot)).ToList();
            var enLAir = rues.Peuple.Gens.Where(p => p.chantier != null && !ouverts.Contains((p.chantier.ouvrage, p.chantier.lot)) && rues.Suivre(p.Cle, out _, out var i, out _) && i.dehors && i.ou.y > cite.Sol(i.ou.x, i.ou.z) + 0.6f).ToList(); if (enLAir.Count > 0) throw Faux(enLAir.Count + " ouvriers en l'air au jour " + cite.Etat.Tick + ", leur chantier est fini : " + enLAir[0].chantier.ouvrage + " " + enLAir[0].chantier.lot);
        }

        static int Compter(VilleDeMontagne ville, string mot, bool dedans = false, bool exact = false) => ville.Batiments.Count(b => b.objet != null && b.objet.activeSelf && (exact ? b.objet.name == mot : dedans ? b.objet.name.Contains(mot) : b.objet.name.StartsWith(mot, StringComparison.Ordinal)));
        internal static Vector3 Sol(CiteDeMontagne cite, Vector2 p) => new Vector3(p.x, cite.Sol(p.x, p.y) + 0.1f, p.y);

        // La caméra devant le lot, un peu de côté, assez haut pour voir sa cour.
        internal static void Viser(CiteDeMontagne cite, VilleDeMontagne ville, LotDuSite l)
        {
            var m = l.A + l.Vers * (l.Largeur / 2) + l.VersLeFond * (l.Profondeur / 2); float cap = Mathf.Atan2(l.VersLeFond.x, l.VersLeFond.y) * Mathf.Rad2Deg; ville.vue.GetComponent<CameraDeLaCite>().Aller(new Vector3(m.x, 0, m.y), cap + 32, 34, 46, true);
        }

        // La photo avait posé la toile devant la caméra : la souris la retrouve sur l'écran.
        internal static void Revenir(VilleDeMontagne ville) { ville.GetComponent<PosteDeLaCite>().Toile.renderMode = RenderMode.ScreenSpaceOverlay; ville.vue.targetTexture = null; ville.vue.ResetAspect(); }
    }
}
