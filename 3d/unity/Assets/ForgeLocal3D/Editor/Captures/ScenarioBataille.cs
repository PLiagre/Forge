using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Threading.Tasks;
using Forge.Bataille;
using Forge.Interface;
using Forge.Interface.Editor;
using Forge.Pont;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.LowLevel;
using UnityEngine.Rendering.Universal;
using UnityEngine.SceneManagement;
using UnityEngine.UI;
using Object = UnityEngine.Object;

namespace ForgeLocal3D.Captures
{
    // Une bataille du joueur menée à la souris, de la carte à la carte, contre le vrai service, qui doit porter son drapeau d'épreuve (`-forgeServiceEpreuve`) : lui seul met deux armées face à face.
    //   1-rencontre  sur la carte, le temps lancé par le joueur s'arrête devant deux armées ; la fenêtre s'ouvre d'elle-même et dit leurs forces ;
    //   2-champ     « Mener la bataille » ouvre le champ que le monde sert, les armées y sont rangées, avant le combat ; joué sans le précédent, il s'ouvre comme `--bataille` ;
    //   3-ordres    un rectangle prend l'aile gauche, un trait tiré à droite la range : le monde a inscrit ces ordres, et personne d'autre n'en a reçu ; la molette tournée sur l'étiquette d'une troupe ennemie en approche ;
    //   4-melee     les lignes se joignent, vues à mi-hauteur ;
    //   5-rangs     la même mêlée au ras des hommes ;
    //   6-fin       le capitaine reprend la main et finit ; les pertes écrites sont celles du monde ;
    //   7-carte     « Revenir à la carte » ramène au lieu du combat : la fenêtre dit les mêmes pertes, et l'armée du pays n'a plus que ceux qui restent.
    // Chaque scénario compare ce qu'il photographie à une lecture neuve de `/bataille`, et échoue sinon.
    static class ScenarioBataille
    {
        internal static int Port = PanneauLieu.DEFAULT_SERVICE_PORT; const int HOMMES = 1500, ADVERSAIRES = 1400, LARGE = 1920, HAUT = 1080; static readonly TimeSpan DELAI = TimeSpan.FromSeconds(60);
        static ChampDeBataille champ; static PosteDeLaBataille poste; static RenderTexture vu, photo; static Camera vitre;
        static InvalidOperationException Faux(string raison) => new InvalidOperationException("bataille : " + raison);
        static Camera Vue => champ.Ville.vue;

        [ScenarioDeCapture("bataille", "1-rencontre", Largeur = LARGE, Hauteur = HAUT)]
        static IEnumerator Rencontre(Camera camera)
        {
            Epreuve(); EssaiDeBataille.Voulu = null; CommandementDesBatailles.Mener = true; for (var e = ScenarioAccueil.OuvrirLaCarte(); e.MoveNext();) yield return null; var (carte, cabinet, guerre) = ScenarioAccueil.Lire(); if (carte.port != Port) throw Faux("la carte lit le port " + carte.port + ", l'épreuve " + Port);
            for (var e = AttentesDeCapture.Jusqua(() => cabinet.Accueil.Montree?.Id == EssaiDeBataille.MAISON && cabinet.Accueil.Commencer.interactable, () => "l'accueil ne propose pas la Savoie d'abord : " + cabinet.Accueil.Montree?.Id); e.MoveNext();) yield return null; for (var e = ScenarioAccueil.Commencer(cabinet); e.MoveNext();) yield return null;
            // Le menu a dit au monde que le joueur mène ses batailles : ce choix part après celui du pays, et l'épreuve le suit.
            for (var e = Attendre(1); e.MoveNext();) yield return null; var montee = Demander(() => { using (var c = new ClientBataille(Port, DELAI)) return c.MonterUneBataille(HOMMES, ADVERSAIRES); }); long cellule = montee.CellId;
            var temps = cabinet.Ecran.Temps.Pause; for (var e = AttentesDeCapture.Jusqua(() => temps.Clic.interactable, () => "le temps ne se lance pas : " + temps.Bulle.Phrase); e.MoveNext();) yield return null; GestesDeCapture.CliquerAuPointeur(cabinet.Ecran.Toile.worldCamera, temps.Clic);
            var fenetre = cabinet.Ecran.Bataille; for (var e = AttentesDeCapture.Jusqua(() => fenetre.Montree != null, () => "aucune bataille ne s'ouvre d'elle-même au tick " + cabinet.Ecran.Etat.Tick); e.MoveNext();) yield return null; var horloge = cabinet.GetComponent<HorlogeDeCarte>();
            for (var e = AttentesDeCapture.Jusqua(() => horloge.EnPause, () => "le temps court derrière la fenêtre"); e.MoveNext();) yield return null; var b = Engagee(fenetre.Montree.Value); if (b.Etat != EngagementLu.RENCONTRE || !b.Retient || b.CellId != cellule) throw Faux("la bataille est « " + b.Etat + " » en " + b.CellId + ", attendue en " + cellule);
            ScenarioAccueil.Viser(carte, guerre, SurLaCarte(carte, b), DEMI_KM); for (var e = Attendre(3); e.MoveNext();) yield return null; Ecrite(cabinet, "la rencontre", b.Camps.SelectMany(c => new[] { c.Hommes, c.Pietons, c.Tireurs, c.Cavaliers }));
            foreach (string geste in new[] { FenetreDeBataille.MENER, FenetreDeBataille.CONFIER, FenetreDeBataille.SE_DEROBER }) if (Commande(cabinet, geste) == null) throw Faux("la fenêtre n'offre pas « " + geste + " »"); yield return carte.camera;
        }

        [ScenarioDeCapture("bataille", "2-champ", Largeur = LARGE, Hauteur = HAUT)]
        static IEnumerator Champ(Camera camera)
        {
            Epreuve(); var cabinet = Object.FindFirstObjectByType<CabinetDeCarte>(); long? menee = cabinet == null ? null : cabinet.Ecran.Bataille.Montree;
            if (menee != null) { GestesDeCapture.CliquerAuPointeur(cabinet.Ecran.Toile.worldCamera, Commande(cabinet, FenetreDeBataille.MENER) ?? throw Faux("« " + FenetreDeBataille.MENER + " » ne se presse pas")); for (var e = AttentesDeCapture.Jusqua(() => SceneManager.GetActiveScene().name == ChampDeBataille.SCENE, () => "le champ ne s'ouvre pas"); e.MoveNext();) yield return null; }
            else { EssaiDeBataille.Voulu = new EssaiDeBataille { Port = Port, Hommes = HOMMES, Adversaires = ADVERSAIRES }; SceneManager.LoadScene(ChampDeBataille.SCENE); }
            yield return null; for (var e = Dresse(); e.MoveNext();) yield return null; if (menee != null && champ.Bataille.Identifiant != menee) throw Faux("la carte ouvre la bataille " + menee + ", le champ montre la " + champ.Bataille.Identifiant);
            var b = Lue(); if (b.Etat != BatailleLue.EN_COURS || b.Camps[champ.Camp].Maison != champ.Dossier.Maison) throw Faux("la bataille est « " + b.Etat + " »"); if (!champ.Meneur.EnPause || champ.Armees.Film.Temps > 0) throw Faux("le combat commence sans le joueur"); Compter(b);
            for (var e = Poser(1.5f); e.MoveNext();) yield return null; yield return vitre;
        }

        [ScenarioDeCapture("bataille", "3-ordres", Largeur = LARGE, Hauteur = HAUT)]
        static IEnumerator Ordres(Camera camera)
        {
            // L'aile gauche : les siennes qui sont à gauche du milieu, sur l'écran.
            champ.SePlacer(true); yield return null; yield return null; var siennes = Enumerable.Range(0, champ.Bataille.Troupes.Length).Where(champ.Main.ALui).ToList(); var points = siennes.SelectMany(Hommes).Where(p => p.x < LARGE * 0.42f).ToList(); if (points.Count < 20) throw Faux("l'aile gauche n'est pas à l'écran");
            var coin = new Vector2(points.Min(p => p.x) - 8, points.Min(p => p.y) - 8); var autre = new Vector2(LARGE * 0.42f, points.Max(p => p.y) + 8); for (var e = Tirer(() => Vers(coin), () => Vers(autre), MouseButton.Left); e.MoveNext();) yield return null;
            var prises = champ.Main.Choisies.ToList(); if (prises.Count < 2 || prises.Count >= siennes.Count) throw Faux("le rectangle a pris " + prises.Count + " troupes sur " + siennes.Count);
            // Un trait à soixante mètres devant elles.
            float2 milieu = 0, face = 0; foreach (int i in prises) { var v = champ.Armees.Scene.Vues[i]; milieu += v.centre; face += v.face; } milieu /= prises.Count; face = math.normalize(face); float2 droite = Rangs.Droite(face), a = milieu + face * 60 - droite * 75, z = milieu + face * 60 + droite * 75; int avant = Lue().Ordres.Count;
            for (var e = Tirer(() => Sol(a), () => Sol(z), MouseButton.Right); e.MoveNext();) yield return null;
            BatailleLue b = null; for (var e = AttentesDeCapture.Jusqua(() => { b = Lue(); return b.Ordres.Count > avant; }, () => "le monde n'a reçu aucun ordre"); e.MoveNext();) yield return null; var neufs = b.Ordres.Skip(avant).ToList();
            if (neufs.Any(o => !o.DuJoueur || o.Ordre != OrdreDeTroupe.AVANCER) || !neufs.Select(o => o.Troupe).OrderBy(i => i).SequenceEqual(prises)) throw Faux("le monde a inscrit " + string.Join(", ", neufs.Select(o => o.Troupe + " " + o.Ordre)) + " pour les troupes " + string.Join(", ", prises));
            foreach (var o in neufs) if (math.dot((float2)o.Vers.Value - milieu, face) < 20) throw Faux("la troupe " + o.Troupe + " n'est pas envoyée devant");
            for (var e = RoulerSurUnFanion(); e.MoveNext();) yield return null; champ.SePlacer(true);
            for (var e = Poser(0.6f); e.MoveNext();) yield return null; yield return vitre;
        }

        [ScenarioDeCapture("bataille", "4-melee", Largeur = LARGE, Hauteur = HAUT)]
        static IEnumerator Melee(Camera camera)
        {
            for (var e = Presser(PosteDeLaBataille.ENGAGER); e.MoveNext();) yield return null; if (champ.Meneur.EnPause) throw Faux("« " + PosteDeLaBataille.ENGAGER + " » ne lance pas le combat");
            // Le reste de l'armée charge ce qu'elle a devant elle : la main la prend tout entière et vise l'ennemi du milieu.
            champ.Main.ToutPrendre(); var ennemi = Enumerable.Range(0, champ.Bataille.Troupes.Length).Where(i => !champ.Main.ALui(i) && champ.Bataille.Troupes[i].Arme == ArmeDeTroupe.Pietons).OrderBy(i => math.abs(champ.Armees.Scene.Vues[i].centre.x)).First(); for (var e = Cliquer(() => Sol(champ.Armees.Scene.Vues[ennemi].centre), MouseButton.Right); e.MoveNext();) yield return null;
            for (var e = Presto(() => Enumerable.Range(0, champ.Bataille.Troupes.Length).Count(i => champ.Armees.Scene.Vues[i].attitude == Attitude.Melee && champ.Bataille.Troupes[i].Arme == ArmeDeTroupe.Pietons) >= 4, "les lignes ne se joignent pas"); e.MoveNext();) yield return null;
            for (var e = Jouer(12); e.MoveNext();) yield return null; Regarder(38, 0); champ.Main.Lacher(); for (var e = Poser(1); e.MoveNext();) yield return null; yield return vitre;
        }

        [ScenarioDeCapture("bataille", "5-rangs", Largeur = LARGE, Hauteur = HAUT)]
        static IEnumerator Rangs_(Camera camera) { Regarder(9, 62); for (var e = Poser(1.5f); e.MoveNext();) yield return null; yield return vitre; }

        [ScenarioDeCapture("bataille", "6-fin", Largeur = LARGE, Hauteur = HAUT)]
        static IEnumerator Fin(Camera camera)
        {
            for (var e = Presser(BarreDesOrdres.CONFIER); e.MoveNext();) yield return null; for (var e = AttentesDeCapture.Jusqua(() => !champ.Menee, () => "le capitaine ne reprend pas la bataille"); e.MoveNext();) yield return null; if (Lue().Camps[champ.Camp].DuJoueur) throw Faux("le monde la dit encore menée par le joueur");
            for (var e = Presto(() => champ.Meneur.Finie, "la bataille ne finit pas"); e.MoveNext();) yield return null; for (var e = AttentesDeCapture.Jusqua(() => poste.Fin != null, () => "la fin ne se dit pas"); e.MoveNext();) yield return null;
            var b = Lue(); if (b.Etat != BatailleLue.FINIE || b.Issue == null) throw Faux("le monde ne la dit pas finie"); Compter(b); string ecrit = string.Join(" / ", DefautsDeLEcran.Textes(poste.Fin.Cadre).Select(t => t.text));
            foreach (var c in b.Camps) foreach (long n in new[] { c.Bilan.Morts, c.Bilan.Blesses, c.Bilan.Fuyards }) if (!ecrit.Contains(TexteDuMonde.Nombre(n))) throw Faux("la fin ne dit pas « " + n + " » : « " + ecrit + " »");
            Debug.Log("CAPTURE bataille : finie au pas " + b.Issue.Pas + " par « " + b.Issue.Regle + " », vainqueur " + b.Issue.Vainqueur + " ; « " + ecrit + " »"); for (var e = Poser(1); e.MoveNext();) yield return null; yield return vitre;
        }

        [ScenarioDeCapture("bataille", "7-carte", Largeur = LARGE, Hauteur = HAUT)]
        static IEnumerator Retour(Camera camera)
        {
            long id = champ.Bataille.Identifiant; int mien = champ.Camp; for (var e = Presser(FinDeBataille.CARTE, poste.Fin.Cadre); e.MoveNext();) yield return null; for (var e = AttentesDeCapture.Jusqua(() => SceneManager.GetActiveScene().name == OuvertureDeLaCarte.SCENE, () => "la carte ne revient pas"); e.MoveNext();) yield return null;
            for (var e = ScenarioAccueil.SuivreLaCarte(false); e.MoveNext();) yield return null; var (carte, cabinet, guerre) = ScenarioAccueil.Lire(); var fenetre = cabinet.Ecran.Bataille; for (var e = AttentesDeCapture.Jusqua(() => fenetre.Montree == id, () => "la fenêtre montre la bataille " + fenetre.Montree + ", pas la " + id); e.MoveNext();) yield return null;
            // La vue s'est posée d'elle-même sur la terre où l'on s'est battu.
            var b = Engagee(id); Vector2 ou = SurLaCarte(carte, b); if (Vector2.Distance(carte.Vue.Vise, ou) > DEMI_KM) throw Faux("la carte revient à " + carte.Vue.Vise + ", la bataille était en " + ou); for (var e = Attendre(3); e.MoveNext();) yield return null;
            if (b.Etat != EngagementLu.FINIE) throw Faux("la bataille est « " + b.Etat + " »"); Ecrite(cabinet, "le bilan", b.Camps.SelectMany(c => new[] { c.Hommes, c.Bilan.Morts, c.Bilan.Blesses, c.Bilan.Fuyards, c.Bilan.Restent }));
            var armees = Demander(() => { using (var c = new ClientGuerre(Port, DELAI)) return c.LireGuerres(); }).Armees.Where(a => b.Camps[mien].Armees.Contains(a.Identifiant)).ToList(); long restent = armees.Sum(a => a.Hommes); if (restent != b.Camps[mien].Bilan.Restent) throw Faux("l'armée du pays compte " + restent + " hommes, le bilan en laisse " + b.Camps[mien].Bilan.Restent);
            Debug.Log("CAPTURE bataille : de retour sur la carte, " + restent + " hommes restent de " + b.Camps[mien].Hommes); yield return carte.camera;
        }

        // ---------- La carte ----------

        const float DEMI_KM = 60;
        static T Demander<T>(Func<Lecture<T>> lire) where T : class { var l = Task.Run(lire).GetAwaiter().GetResult(); return l.Presente ? l.Donnees : throw Faux(l.Absence); }
        static EngagementLu Engagee(long id) => Demander(() => { using (var c = new ClientAffaires(Port, DELAI)) return c.Lire(); }).Batailles.SingleOrDefault(b => b.Identifiant == id) ?? throw Faux("le monde ne connaît pas la bataille " + id);
        static Vector2 SurLaCarte(CarteDessinee carte, EngagementLu b) { var p = carte.PositionSurLaCarte(b.Point, 0) ?? throw Faux("la bataille est hors de la carte"); return new Vector2(p.x, p.z); }
        static Button Commande(CabinetDeCarte cabinet, string nom) => cabinet.Ecran.Bataille.Cadre.GetComponentsInChildren<Button>().SingleOrDefault(b => b.name == nom && b.interactable);
        // Chacun de ces nombres du monde est écrit dans la fenêtre, et rien n'y est muet ni coupé.
        static void Ecrite(CabinetDeCarte cabinet, string quoi, IEnumerable<long> nombres)
        {
            var cadre = cabinet.Ecran.Bataille.Cadre; string ecrit = string.Join(" / ", DefautsDeLEcran.Textes(cadre).Select(t => t.text)); foreach (long n in nombres) if (!ecrit.Contains(TexteDuMonde.Nombre(n))) throw Faux(quoi + " ne dit pas « " + TexteDuMonde.Nombre(n) + " » : « " + ecrit + " »");
            var defauts = DefautsDeLEcran.Tous(cadre, new string[0]).ToArray(); if (defauts.Length > 0) throw Faux(quoi + ", " + defauts.Length + " défauts : " + string.Join(" ; ", defauts.Take(8))); Debug.Log("CAPTURE bataille : " + quoi + " : « " + ecrit + " »");
        }

        // ---------- Le monde ----------

        static void Epreuve() { InputSystem.settings.backgroundBehavior = InputSettings.BackgroundBehavior.IgnoreFocus; InputSystem.settings.editorInputBehaviorInPlayMode = InputSettings.EditorInputBehaviorInPlayMode.AllDeviceInputAlwaysGoesToGameView; } // une épreuve sans fenêtre n'a jamais le focus
        static BatailleLue Lue() { long id = champ.Bataille.Identifiant; var l = Task.Run(() => { using (var c = new ClientBataille(Port, DELAI)) return c.Lire(id); }).GetAwaiter().GetResult(); return l.Presente ? l.Donnees : throw Faux(l.Absence); }

        // Les hommes que l'on voit, debout, tombés et partis, sont ceux que le monde compte au pas montré.
        static void Compter(BatailleLue b)
        {
            var film = champ.Armees.Film; var p = b.Deroulement[film.Temps >= film.Fin ? film.Dernier : film.Intervalle]; for (int i = 0; i < p.Troupes.Length; i++) { var vu = champ.Armees.Hommes.Compter(i); var e = p.Troupes[i]; if (vu != (e.Hommes, e.Morts + e.Blesses, e.Fuyards)) throw Faux("troupe " + i + " : " + vu + " à l'écran, " + (e.Hommes, e.Morts + e.Blesses, e.Fuyards) + " au monde"); }
        }

        // ---------- L'écran ----------

        // Une caméra ne voit pas une toile posée sur l'écran. La vitre, loin du monde, ne montre donc que la toile, et derrière elle ce que rend la caméra du champ : une photo d'elle est ce que le joueur a sous les yeux, le champ adouci d'une image à l'autre et les lettres nettes.
        static void Vitrer()
        {
            if (vu == null) { vu = new RenderTexture(LARGE, HAUT, 24) { name = "Le champ" }; photo = new RenderTexture(LARGE, HAUT, 24) { name = "L'écran du joueur" }; }
            Vue.targetTexture = vu; Vue.aspect = (float)LARGE / HAUT; vitre = new GameObject("Vitre").AddComponent<Camera>(); vitre.transform.position = Vector3.down * 50000; vitre.clearFlags = CameraClearFlags.SolidColor; vitre.backgroundColor = Color.black; vitre.nearClipPlane = 1; vitre.farClipPlane = 200; vitre.depth = Vue.depth + 1; vitre.targetTexture = photo; vitre.aspect = Vue.aspect; var reglage = vitre.GetUniversalAdditionalCameraData(); reglage.antialiasing = AntialiasingMode.None; reglage.renderPostProcessing = false; reglage.renderShadows = false;
            poste.Toile.renderMode = RenderMode.ScreenSpaceCamera; poste.Toile.worldCamera = vitre; poste.Toile.planeDistance = 100; var fond = Pieces.Couvrir(poste.Toile.transform, "Le champ vu").gameObject.AddComponent<RawImage>(); fond.texture = vu; fond.raycastTarget = false; fond.transform.SetAsFirstSibling();
        }

        // Attend que le champ se dresse et que le voile se lève, au format de la photo.
        static IEnumerator Dresse()
        {
            for (var a = Jusqua(50, () => { champ = Object.FindFirstObjectByType<ChampDeBataille>(); if (champ != null && champ.Absence != null) throw Faux(champ.Absence); return champ != null && champ.Main != null; }, () => "le champ ne se dresse pas"); a.MoveNext();) yield return null;
            poste = champ.GetComponent<PosteDeLaBataille>(); Vitrer();
            champ.SePlacer(true); Etat(Vector2.one * -1, false); for (var a = AttentesDeCapture.Jusqua(() => !poste.Voilee, () => "le voile ne se lève pas"); a.MoveNext();) yield return null;
        }
        static IEnumerator Jusqua(double secondes, Func<bool> fini, Func<string> sinon) { double borne = Time.realtimeSinceStartupAsDouble + secondes; while (!fini()) { if (Time.realtimeSinceStartupAsDouble > borne) throw Faux(sinon() + " en " + secondes + " s"); yield return null; } }
        static IEnumerator Attendre(float secondes) { float fin = Time.realtimeSinceStartup + secondes; for (int i = 0; i < 20 || Time.realtimeSinceStartup < fin; i++) yield return null; }

        // Joue la bataille aussi vite que le monde répond, jusqu'à ce que `vrai` ; et `duree` secondes de bataille à l'allure ordinaire.
        static IEnumerator Presto(Func<bool> vrai, string sinon) { champ.Meneur.Reprendre(); champ.Meneur.Vitesse = 8; for (var a = Jusqua(50, () => { for (int k = 0; k < 12 && !vrai(); k++) champ.Meneur.Pas(0.1f, Time.realtimeSinceStartupAsDouble); return vrai(); }, () => sinon + " (pas " + champ.Armees.Film.Dernier + ")"); a.MoveNext();) yield return null; champ.Meneur.Vitesse = 1; }
        static IEnumerator Jouer(double duree) { double fin = champ.Armees.Film.Temps + duree; champ.Meneur.Vitesse = 2; for (var a = Jusqua(40, () => champ.Armees.Film.Temps >= fin || champ.Meneur.Finie, () => "la bataille n'avance pas"); a.MoveNext();) yield return null; champ.Meneur.Vitesse = 1; }

        // La plus grosse mêlée de piétons, vue de cette distance, `cote` degrés à côté de l'axe des siens.
        static void Regarder(float distance, float cote)
        {
            var vues = champ.Armees.Scene.Vues; var m = Enumerable.Range(0, vues.Count).Where(i => vues[i].attitude == Attitude.Melee && champ.Main.ALui(i)).OrderByDescending(i => vues[i].hommes).ToList(); if (m.Count == 0) throw Faux("aucune des siennes ne se bat"); var v = vues[m[0]]; float2 vers = v.cible >= 0 ? math.normalizesafe(vues[v.cible].centre - v.centre, v.face) : v.face, ou = v.centre + vers * (v.profondeur / 2); champ.Oeil.Aller(new Vector2(ou.x, ou.y), math.degrees(math.atan2(vers.x, vers.y)) + cote, distance, true, 0);
        }

        // La souris quitte l'écran : ce qu'elle désignait ne se nomme plus sur la photo.
        static IEnumerator Poser(float secondes) { Etat(Vector2.one * -1, false); for (var e = Attendre(secondes); e.MoveNext();) yield return null; Lisible(); }
        // Ce que le joueur a sous les yeux se lit en entier : aucune commande muette ou sans icône, aucun texte hors de sa boîte, aucun identifiant du monde.
        static void Lisible() { var defauts = DefautsDeLEcran.Tous(poste.Toile.transform, new[] { champ.Dossier.Maison, champ.Dossier.Pays(0), champ.Dossier.Pays(1) }.Where(i => !string.IsNullOrEmpty(i)).ToArray()).ToArray(); if (defauts.Length > 0) throw Faux(defauts.Length + " défauts à l'écran : " + string.Join(" ; ", defauts.Take(12))); }

        // ---------- La souris ----------

        static Vector2 Sol(float2 p) { var e = Vue.WorldToScreenPoint(new Vector3(p.x, champ.Terrain.Hauteur(p.x, p.y), p.y)); return e.z > 0 ? new Vector2(e.x, e.y) : throw Faux("le point " + p + " est derrière la caméra"); }
        static Vector2 Vers(Vector2 p) => new Vector2(Mathf.Clamp(p.x, 4, LARGE - 4), Mathf.Clamp(p.y, 4, HAUT - 4));
        static IEnumerable<Vector2> Hommes(int troupe) { var h = champ.Armees.Hommes; for (int p = 0; p < h.Debout(troupe); p += 6) { var ou = h.Tous[h.Homme(troupe, p)].ou; yield return Sol(ou); } }

        static void Etat(Vector2 ou, bool presse, MouseButton bouton = MouseButton.Left) { var e = new MouseState { position = ou }; InputSystem.QueueStateEvent(Mouse.current ?? InputSystem.AddDevice<Mouse>(), presse ? e.WithButton(bouton) : e); }
        // La molette, quatre crans, sur l'étiquette d'une troupe ennemie que rien ne couvre : la caméra vise bien plus près d'elle.
        static IEnumerator RoulerSurUnFanion()
        {
            Vector2 Fanion(int i) { Canvas.ForceUpdateCanvases(); var coins = new Vector3[4]; ((RectTransform)poste.Toile.GetComponentsInChildren<RectTransform>().Single(r => r.name == "Fanion " + champ.Bataille.Troupes[i].Identifiant)).GetWorldCorners(coins); return RectTransformUtility.WorldToScreenPoint(vitre, (coins[0] + coins[2]) / 2); }
            float Loin(int i) => math.distance(champ.Oeil.Vise, champ.Armees.Scene.Vues[i].centre); var montres = new HashSet<string>(poste.Toile.GetComponentsInChildren<RectTransform>().Select(r => r.name));
            foreach (int i in Enumerable.Range(0, champ.Bataille.Troupes.Length).Where(i => !champ.Main.ALui(i) && montres.Contains("Fanion " + champ.Bataille.Troupes[i].Identifiant)))
            {
                // La main reste où était l'étiquette au premier cran, qui glisse dessous.
                for (int k = 0; k < 4; k++) { Etat(Fanion(i), false); yield return null; } if (champ.Main.Designee != i) continue; float avant = Loin(i); var ici = Fanion(i);
                for (int cran = 0; cran < 7; cran++) { InputSystem.QueueStateEvent(Mouse.current, new MouseState { position = ici, scroll = new Vector2(0, 120) }); yield return null; for (int k = 0; k < 4; k++) { Etat(ici, false); yield return null; } }
                for (var e = Attendre(1); e.MoveNext();) yield return null; if (avant < 60 || Loin(i) > avant * 0.35f) throw Faux("la molette sur l'étiquette de la troupe " + i + " mène de " + avant + " m à " + Loin(i) + " m d'elle"); yield break;
            }
            throw Faux("aucune étiquette ennemie ne se laisse montrer");
        }
        static IEnumerator Cliquer(Func<Vector2> cible, MouseButton bouton = MouseButton.Left) { foreach (bool presse in new[] { false, true, false }) for (int i = 0; i < 3; i++) { Etat(cible(), presse, bouton); yield return null; } }
        static IEnumerator Tirer(Func<Vector2> de, Func<Vector2> a, MouseButton bouton)
        {
            for (int i = 0; i < 3; i++) { Etat(de(), false); yield return null; } for (int i = 0; i <= 14; i++) { Etat(Vector2.Lerp(de(), a(), Mathf.Clamp01((i - 1) / 12f)), true, bouton); yield return null; } for (int i = 0; i < 3; i++) { Etat(a(), false); yield return null; }
        }
        static IEnumerator Presser(string nom, Component dans = null)
        {
            var tous = (dans != null ? dans : poste.Toile).GetComponentsInChildren<Button>(); var b = tous.Where(x => x.name == nom).ToArray(); if (b.Length != 1) throw Faux("« " + nom + " » : " + b.Length + " commandes parmi " + string.Join(", ", tous.Select(x => x.name))); if (!b[0].interactable) throw Faux("« " + nom + " » est inactif");
            Vector2 Milieu() { Canvas.ForceUpdateCanvases(); var coins = new Vector3[4]; ((RectTransform)b[0].transform).GetWorldCorners(coins); return RectTransformUtility.WorldToScreenPoint(vitre, (coins[0] + coins[2]) / 2); } for (var c = Cliquer(Milieu); c.MoveNext();) yield return null;
        }
    }
}
