using System;
using System.Collections;
using System.Linq;
using System.Threading.Tasks;
using Forge.Montagne;
using Forge.Pont;
using UnityEngine;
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
    //   7-sauts        le décor n'a rien vu pendant quatre mois : il rejoint d'un coup une maison bâtie puis remise en chantier, et un
    //                  château qui a gagné une étape.
    // Chaque scénario compare ce qu'il photographie à une lecture neuve de `/cite`, et échoue sinon.
    static class ScenarioBatirChambery
    {
        const string SAVOIE = "grande-12"; const long CHAMBERY = 10433;
        const int AVANT_DE_BATIR = 40; // les jours qu'il faut au grenier pour se garnir
        static int lot = -1;
        static InvalidOperationException Faux(string raison) => new InvalidOperationException("chambery-batir : " + raison);

        [ScenarioDeCapture("chambery-batir", "1-parcelle", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Parcelle(Camera camera)
        {
            InputSystem.settings.backgroundBehavior = InputSettings.BackgroundBehavior.IgnoreFocus; InputSystem.settings.editorInputBehaviorInPlayMode = InputSettings.EditorInputBehaviorInPlayMode.AllDeviceInputAlwaysGoesToGameView; // une épreuve sans fenêtre n'a jamais le focus
            GestesDeCapture.Deposer(PanneauLieu.DEFAULT_SERVICE_PORT, "{\"type\":\"choisir_depart\",\"maison\":\"" + SAVOIE + "\"}"); var jours = Jouer(PanneauLieu.DEFAULT_SERVICE_PORT, AVANT_DE_BATIR); while (jours.MoveNext()) yield return null;
            SceneManager.LoadScene(CiteDeMontagne.SCENE); yield return null; var e = ScenarioChambery.Dressee(); while (e.MoveNext()) yield return null;
            var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); var poste = cite.GetComponent<PosteDeLaCite>(); for (var a = AttentesDeCapture.Jusqua(() => poste.Travaux != null && !poste.Voilee, () => "le feuillet des travaux ne s'ouvre pas"); a.MoveNext();) yield return null;
            if (cite.Etat.Joueur != SAVOIE || cite.Etat.Chantiers.Count > 0) throw Faux("la ville n'est pas au joueur, ou bâtit déjà");
            var geste = Presser(poste, "Construire (B)"); while (geste.MoveNext()) yield return null; if (!poste.Construit) throw Faux("le mode construction ne s'ouvre pas");

            // Une parcelle libre de la ville close, où le sol se voit : la plus grande de celles qui peuvent porter deux étages.
            var l = cite.Site.Lots.Where(x => cite.Libre(x) && x.Quartier == "bourg" && x.Etages == 2 && x.Usage != "etable").OrderByDescending(x => x.Largeur * x.Fond).First(); lot = l.Rang;
            Viser(cite, ville, l); for (int i = 0; i < 4; i++) yield return null;
            geste = Cliquer(ville.vue.WorldToScreenPoint(Sol(cite, l.A + l.Vers * (l.Largeur / 2) + l.VersLeFond * (l.Profondeur / 2)))); while (geste.MoveNext()) yield return null;
            if (poste.Travaux.Cible is not ("maison", int vise) || vise != lot) throw Faux("le clic sur la parcelle " + lot + " choisit " + poste.Travaux.Cible);
            geste = Presser(poste, "Logis"); while (geste.MoveNext()) yield return null; geste = Commander(cite, poste, FeuilletDesTravaux.BATIR); while (geste.MoveNext()) yield return null;
            var c = Lue(cite); if (!c.Promis.Contains(("maison", lot))) throw Faux("le monde n'a pas reçu l'ordre");

            // La charpente se lève : le monde avance d'un jour à la fois, et le décor suit.
            for (int j = 0; j < 40 && !(cite.Chantiers.FirstOrDefault()?.Etapes[1].Monte > 0.5); j++) { jours = Jouer(cite.port, 1); while (jours.MoveNext()) yield return null; geste = Suivre(cite); while (geste.MoveNext()) yield return null; }
            var o = cite.Chantiers.Single(); if (o.Lot != lot || o.Usage != "logis" || o.Vers != 1 || o.Etapes[0].Monte < 1) throw Faux("le chantier montré n'est pas celui qu'on a ordonné : " + o.Ouvrage + " " + o.Lot + " " + o.Usage);
            if (Compter(ville, "Chantier " + lot + " ") < 4) throw Faux("le chantier ne se voit pas"); if (cite.Libre(cite.Site.Lots[lot])) throw Faux("la parcelle se dit encore libre");
            Debug.Log("CAPTURE chambery-batir : parcelle " + lot + ", " + o.EtapeDite + " montée à " + o.Etapes[1].Monte.ToString("P0") + " au jour " + cite.Etat.Tick + " ; « " + poste.Travaux.Texte.Replace("\n", " / ") + " »");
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
            var poste = cite.GetComponent<PosteDeLaCite>(); for (var a = AttentesDeCapture.Jusqua(() => poste.Travaux.Texte.StartsWith(cite.Etat.Niveaux[niveau - 1], StringComparison.Ordinal), () => "le feuillet dit « " + poste.Travaux.Texte + " »"); a.MoveNext();) yield return null;
            Debug.Log("CAPTURE chambery-batir : maison " + lot + " de niveau " + niveau + ", " + debout.Etages + " étages, au jour " + cite.Etat.Tick + " ; grenier " + cite.Etat.GrenierKg.ToString("0") + " kg");
            var m = ScenarioChambery.Montrer(ville); while (m.MoveNext()) yield return null; yield return ville.vue;
        }

        // Clique la maison, presse « Améliorer », et suit le chantier jusqu'au bout.
        static IEnumerator Ameliorer(int niveau)
        {
            var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); var poste = cite.GetComponent<PosteDeLaCite>(); Revenir(ville); poste.Travaux.Viser(null); yield return null;
            var b = cite.Maisons[lot]; geste(b, out Vector3 pignon); var clic = Cliquer(ville.vue.WorldToScreenPoint(pignon)); while (clic.MoveNext()) yield return null;
            if (poste.Travaux.Cible is not ("maison", int vise) || vise != lot) throw Faux("le clic sur la maison " + lot + " choisit " + poste.Travaux.Cible);
            clic = Commander(cite, poste, FeuilletDesTravaux.AMELIORER); while (clic.MoveNext()) yield return null;
            bool tombee = false; for (int j = 0; j < 40 && !tombee; j++) { var jours = Jouer(cite.port, 1); while (jours.MoveNext()) yield return null; var s = Suivre(cite); while (s.MoveNext()) yield return null; tombee = cite.Chantiers.Any() && cite.MaisonSur(lot) == null; }
            if (!tombee || Compter(ville, "Chantier " + lot + " ") < 4) throw Faux("la vieille maison ne cède pas la place à la neuve");
            var fin = Achever(niveau); while (fin.MoveNext()) yield return fin.Current;
            static void geste(Batiment m, out Vector3 ou) { var e = m.maison.emprise; ou = m.objet.transform.TransformPoint(new Vector3((e.x + e.z) / 2, m.maison.hauteurDuMur * 0.8f, e.y)); }
        }

        [ScenarioDeCapture("chambery-batir", "5-chantier", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator ChantierDuChateau(Camera camera)
        {
            var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); var poste = cite.GetComponent<PosteDeLaCite>(); Revenir(ville); poste.Travaux.Viser(null); if (cite.EtapeDeLaForteresse != 1) throw Faux("le château est déjà à l'étape " + cite.EtapeDeLaForteresse);
            ville.vue.GetComponent<CameraDeLaCite>().Aller(new Vector3(-244, 0, -150), 236, 33, 165, true); for (int i = 0; i < 4; i++) yield return null;
            var tour = ville.Batiments.First(b => b.objet.name.StartsWith("Château tour_carree", StringComparison.Ordinal)); var clic = Cliquer(ville.vue.WorldToScreenPoint(tour.objet.transform.position + Vector3.up * 9)); while (clic.MoveNext()) yield return null;
            if (poste.Travaux.Cible != (ClientCite.FORTERESSE, -1)) throw Faux("le clic sur la tour choisit " + poste.Travaux.Cible);
            clic = Commander(cite, poste, FeuilletDesTravaux.AGRANDIR); while (clic.MoveNext()) yield return null;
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
            var m = ScenarioChambery.Montrer(ville); while (m.MoveNext()) yield return null; yield return ville.vue;
        }

        // Le monde avance sans que la ville le relise : un chantier ouvert et fini, un autre qui le suit au même endroit, une étape gagnée
        // sans qu'on ait vu son chantier. Tout doit se retrouver à sa place, et rien ne rester de ce qui est fini.
        [ScenarioDeCapture("chambery-batir", "7-sauts", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Sauts(Camera camera)
        {
            var cite = ScenarioChambery.Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); Revenir(ville); cite.GetComponent<PosteDeLaCite>().Travaux.Viser(null); int autre = cite.Site.Lots.First(l => cite.Libre(l) && l.Quartier == "bourg" && l.Rang != lot).Rang; SaisonDeLaCite.Suspendues = true;
            IEnumerator Ordonner(string geste, int jours) { GestesDeCapture.Deposer(cite.port, geste); for (int j = 0; j < jours; j += 10) { var tick = Jouer(cite.port, Math.Min(10, jours - j)); while (tick.MoveNext()) yield return null; } }
            var o = Ordonner(ClientCite.Batir(SAVOIE, CHAMBERY, autre, "logis"), 30); while (o.MoveNext()) yield return null; o = Ordonner(ClientCite.Agrandir(SAVOIE, CHAMBERY, ClientCite.FORTERESSE), 90); while (o.MoveNext()) yield return null; o = Ordonner(ClientCite.Ameliorer(SAVOIE, CHAMBERY, autre), 7); while (o.MoveNext()) yield return null;
            if (cite.MaisonSur(autre) != null || cite.EtapeDeLaForteresse != 2) throw Faux("le décor a relu le monde pendant qu'il était suspendu"); var servie = Lue(cite); if (servie.Forteresse != 3 || servie.Chantiers.Count != 1 || servie.Chantiers[0].Lot != autre || !(servie.Chantiers[0].Etapes[1].Part > 0)) throw Faux("le monde n'a pas sauté comme prévu : château " + servie.Forteresse + ", " + servie.Chantiers.Count + " chantiers");
            SaisonDeLaCite.Suspendues = false; o = Suivre(cite); while (o.MoveNext()) yield return null;
            if (cite.EtapeDeLaForteresse != 3 || Compter(ville, "Château tour_ronde") != 6 || Compter(ville, "échafaudage", true) != 1) throw Faux("le château n'a pas rejoint sa troisième étape : " + cite.EtapeDeLaForteresse + ", " + Compter(ville, "Château tour_ronde") + " tours rondes"); if (cite.MaisonSur(autre) != null || cite.Maisons.ContainsKey(autre) || Compter(ville, "Chantier " + autre + " ") < 4) throw Faux("la maison remise en chantier est encore debout, ou son chantier manque");
            o = Suite(cite, 20); while (o.MoveNext()) yield return null; if (cite.MaisonSur(autre)?.Niveau != 2 || Compter(ville, "Chantier ") > 0 || !cite.Maisons.ContainsKey(autre)) throw Faux("il reste un chantier, ou la maison améliorée manque");
            ville.vue.GetComponent<CameraDeLaCite>().Aller(new Vector3(-244, 0, -150), 236, 33, 165, true); Debug.Log("CAPTURE chambery-batir : après un saut, château à l'étape 3 et maison " + autre + " de niveau 2, au jour " + cite.Etat.Tick);
            var m = ScenarioChambery.Montrer(ville); while (m.MoveNext()) yield return null; yield return ville.vue;
        }
        static IEnumerator Suite(CiteDeMontagne cite, int fois) { for (int j = 0; j < fois && cite.Chantiers.Any(); j++) { var jours = Jouer(cite.port, 4); while (jours.MoveNext()) yield return null; var s = Suivre(cite); while (s.MoveNext()) yield return null; } }

        // ---------- La souris, le monde ----------

        static Mouse Souris() => Mouse.current ?? InputSystem.AddDevice<Mouse>();

        // La souris va là, presse, relâche. Rien n'appelle le bouton ni la ville : ils voient passer la souris.
        static IEnumerator Cliquer(Vector2 ecran)
        {
            if (ecran.x < 0 || ecran.y < 0 || ecran.x > Screen.width || ecran.y > Screen.height) throw Faux("la souris sortirait de l'écran : " + ecran + " sur " + Screen.width + " × " + Screen.height);
            var souris = Souris(); void Etat(bool presse) { var e = new MouseState { position = ecran }; InputSystem.QueueStateEvent(souris, presse ? e.WithButton(MouseButton.Left) : e); }
            Etat(false); for (int i = 0; i < 3; i++) yield return null; Etat(true); for (int i = 0; i < 3; i++) yield return null; Etat(false); for (int i = 0; i < 3; i++) yield return null;
        }

        static IEnumerator Presser(PosteDeLaCite poste, string nom)
        {
            var bouton = poste.Toile.GetComponentsInChildren<Button>().SingleOrDefault(b => b.name == nom) ?? throw Faux("bouton « " + nom + " » absent de l'écran"); if (!bouton.interactable) throw Faux("« " + nom + " » est inactif");
            Canvas.ForceUpdateCanvases(); var coins = new Vector3[4]; ((RectTransform)bouton.transform).GetWorldCorners(coins); var clic = Cliquer((coins[0] + coins[2]) / 2); while (clic.MoveNext()) yield return null;
        }

        // Presse la commande du feuillet quand le devis la permet, et attend que le monde ait reçu l'ordre.
        static IEnumerator Commander(CiteDeMontagne cite, PosteDeLaCite poste, string mot)
        {
            for (var a = AttentesDeCapture.Jusqua(() => poste.Travaux.Pret && poste.Travaux.Ordonner.GetComponentInChildren<Text>().text == mot, () => "« " + mot + " » ne s'offre pas : « " + poste.Travaux.Texte + " »"); a.MoveNext();) yield return null;
            var cible = poste.Travaux.Cible.Value; var clic = Presser(poste, poste.Travaux.Ordonner.name); while (clic.MoveNext()) yield return null;
            for (var a = AttentesDeCapture.Jusqua(() => cite.Promis(cible.ouvrage, cible.lot), () => "l'ordre ne part pas : « " + poste.Travaux.Texte + " »"); a.MoveNext();) yield return null;
        }

        static IEnumerator Jouer(int port, int jours)
        {
            var tick = AttentesDeCapture.PousserTick(port, jours); for (var a = AttentesDeCapture.Attendre(tick, "le monde n'avance pas"); a.MoveNext();) yield return null;
            if (tick.Result.statut != 200) throw Faux("le monde n'avance pas : " + tick.Result.corps);
        }

        static CiteLue Lue(CiteDeMontagne cite)
        {
            int port = cite.port; var l = Task.Run(() => { using (var c = new ClientCite(port, TimeSpan.FromSeconds(20))) return c.Lire(CHAMBERY); }).GetAwaiter().GetResult(); return l.Presente ? l.Donnees : throw Faux(l.Absence);
        }

        // Attend que le décor montre le jour servi, jusqu'à la dernière poutre.
        static IEnumerator Suivre(CiteDeMontagne cite)
        {
            long tick = Lue(cite).Tick; cite.Relire(); for (var a = AttentesDeCapture.Jusqua(() => { if (cite.Absence != null) throw Faux(cite.Absence); return cite.Etat.Tick >= tick && cite.Accordee; }, () => "le décor est au jour " + cite.Etat.Tick + ", le monde au jour " + tick); a.MoveNext();) yield return null;
        }

        static int Compter(VilleDeMontagne ville, string mot, bool dedans = false) => ville.Batiments.Count(b => b.objet != null && b.objet.activeSelf && (dedans ? b.objet.name.Contains(mot) : b.objet.name.StartsWith(mot, StringComparison.Ordinal)));
        static Vector3 Sol(CiteDeMontagne cite, Vector2 p) => new Vector3(p.x, cite.Sol(p.x, p.y) + 0.1f, p.y);

        // La caméra devant le lot, un peu de côté, assez haut pour voir sa cour.
        static void Viser(CiteDeMontagne cite, VilleDeMontagne ville, LotDuSite l)
        {
            var m = l.A + l.Vers * (l.Largeur / 2) + l.VersLeFond * (l.Profondeur / 2); float cap = Mathf.Atan2(l.VersLeFond.x, l.VersLeFond.y) * Mathf.Rad2Deg; ville.vue.GetComponent<CameraDeLaCite>().Aller(new Vector3(m.x, 0, m.y), cap + 32, 34, 46, true);
        }

        // La photo avait posé les feuillets devant la caméra : la souris les retrouve sur l'écran.
        static void Revenir(VilleDeMontagne ville) { ville.GetComponent<PosteDeLaCite>().Toile.renderMode = RenderMode.ScreenSpaceOverlay; ville.vue.ResetAspect(); }
    }
}
