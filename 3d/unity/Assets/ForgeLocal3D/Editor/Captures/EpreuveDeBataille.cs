using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using Forge.Bataille;
using Forge.Interface;
using Forge.Interface.Editor;
using Forge.Montagne;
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
    // Ce que partagent les épreuves qui se jouent sur un champ, en rase campagne comme dans une ville : le vrai service, l'écran tel que le joueur le voit, et sa souris.
    static class EpreuveDeBataille
    {
        internal static int Port = PanneauLieu.DEFAULT_SERVICE_PORT; internal const int LARGE = 1920, HAUT = 1080, PREMIER_JOUR = 0; internal static readonly TimeSpan DELAI = TimeSpan.FromSeconds(60);
        internal static ChampDeBataille champ; internal static PosteDeLaBataille poste; internal static Camera vitre; static RenderTexture vu, photo;
        internal static InvalidOperationException Faux(string raison) => new InvalidOperationException("bataille : " + raison);
        internal static Camera Vue => champ.Ville.vue;

        // ---------- La carte ----------

        internal const float DEMI_KM = 60;
        internal static T Demander<T>(Func<Lecture<T>> lire) where T : class { var l = Task.Run(lire).GetAwaiter().GetResult(); return l.Presente ? l.Donnees : throw Faux(l.Absence); }
        internal static EngagementLu Engagee(long id) => Demander(() => { using (var c = new ClientAffaires(Port, DELAI)) return c.Lire(); }).Batailles.SingleOrDefault(b => b.Identifiant == id) ?? throw Faux("le monde ne connaît pas la bataille " + id);
        internal static Vector2 SurLaCarte(CarteDessinee carte, EngagementLu b) { var p = carte.PositionSurLaCarte(b.Point, 0) ?? throw Faux("la bataille est hors de la carte"); return new Vector2(p.x, p.z); }
        internal static Button Commande(CabinetDeCarte cabinet, string nom) => cabinet.Ecran.Bataille.Cadre.GetComponentsInChildren<Button>().SingleOrDefault(b => b.name == nom && b.interactable);
        // Chacun de ces nombres du monde est écrit dans la fenêtre, et rien n'y est muet ni coupé.
        internal static void Ecrite(CabinetDeCarte cabinet, string quoi, IEnumerable<long> nombres)
        {
            var cadre = cabinet.Ecran.Bataille.Cadre; string ecrit = string.Join(" / ", DefautsDeLEcran.Textes(cadre).Select(t => t.text)); foreach (long n in nombres) if (!ecrit.Contains(TexteDuMonde.Nombre(n))) throw Faux(quoi + " ne dit pas « " + TexteDuMonde.Nombre(n) + " » : « " + ecrit + " »");
            Lisible(cadre, quoi); Debug.Log("CAPTURE bataille : " + quoi + " : « " + ecrit + " »");
        }

        // Rien sous ce cadre n'est muet, sans icône, coupé ni sorti de sa boîte.
        internal static void Lisible(Transform cadre, string quoi, params string[] identifiants) { var defauts = DefautsDeLEcran.Tous(cadre, identifiants); if (defauts.Length > 0) throw Faux(quoi + ", " + defauts.Length + " défauts : " + string.Join(" ; ", defauts.Take(12))); }

        // La carte s'ouvre sur l'accueil : le joueur y prend la Savoie, et mène ses batailles lui-même. Un jour se joue, le monde attend la suite.
        internal static IEnumerator PrendreLaSavoie()
        {
            Epreuve(); EssaiDeBataille.Voulu = null; CommandementDesBatailles.Mener = true; for (var e = ScenarioAccueil.OuvrirLaCarte(); e.MoveNext();) yield return null; var (carte, cabinet, _) = ScenarioAccueil.Lire(); if (carte.port != Port) throw Faux("la carte lit le port " + carte.port + ", l'épreuve " + Port);
            for (var e = AttentesDeCapture.Jusqua(() => cabinet.Accueil.Montree?.Id == EssaiDeBataille.MAISON && cabinet.Accueil.Commencer.interactable, () => "l'accueil ne propose pas la Savoie d'abord : " + cabinet.Accueil.Montree?.Id); e.MoveNext();) yield return null; for (var e = ScenarioAccueil.Commencer(cabinet); e.MoveNext();) yield return null;
            // Le menu a dit au monde que le joueur mène ses batailles : ce choix part après celui du pays, et l'épreuve le suit.
            for (var e = Attendre(1); e.MoveNext();) yield return null;
        }
        // Lance le temps par son bouton : il s'arrête de lui-même devant une bataille, dont la fenêtre s'ouvre seule. Rend cette bataille telle que le monde la dit, la carte posée sur elle.
        internal static IEnumerator Rencontrer(Action<EngagementLu> rendre)
        {
            var (carte, cabinet, guerre) = ScenarioAccueil.Lire(); var temps = cabinet.Ecran.Temps.Pause; for (var e = AttentesDeCapture.Jusqua(() => temps.Clic.interactable, () => "le temps ne se lance pas : " + temps.Bulle.Phrase); e.MoveNext();) yield return null; GestesDeCapture.CliquerAuPointeur(cabinet.Ecran.Toile.worldCamera, temps.Clic);
            var fenetre = cabinet.Ecran.Bataille; for (var e = AttentesDeCapture.Jusqua(() => fenetre.Montree != null, () => "aucune bataille ne s'ouvre d'elle-même au tick " + cabinet.Ecran.Etat.Tick); e.MoveNext();) yield return null; var horloge = cabinet.GetComponent<HorlogeDeCarte>();
            for (var e = AttentesDeCapture.Jusqua(() => horloge.EnPause, () => "le temps court derrière la fenêtre"); e.MoveNext();) yield return null; var b = Engagee(fenetre.Montree.Value); if (b.Etat != EngagementLu.RENCONTRE || !b.Retient) throw Faux("la bataille est « " + b.Etat + " »");
            ScenarioAccueil.Viser(carte, guerre, SurLaCarte(carte, b), DEMI_KM); for (var e = Attendre(3); e.MoveNext();) yield return null; Ecrite(cabinet, "la rencontre", b.Camps.SelectMany(c => new[] { c.Hommes, c.Pietons, c.Tireurs, c.Cavaliers })); rendre(b);
        }
        internal static void Offre(CabinetDeCarte cabinet, params string[] gestes) { foreach (string g in gestes) if (Commande(cabinet, g) == null) throw Faux("la fenêtre n'offre pas « " + g + " »"); }

        // ---------- Le champ, du début à la fin ----------

        // « Mener la bataille », pressé dans la fenêtre de la carte ; sans carte, le champ s'ouvre sur cet essai. Attend qu'il se dresse : le combat attend le joueur.
        internal static IEnumerator Mener(EssaiDeBataille essai)
        {
            Epreuve(); var cabinet = Object.FindFirstObjectByType<CabinetDeCarte>(); long? menee = cabinet == null ? null : cabinet.Ecran.Bataille.Montree;
            if (menee != null) { GestesDeCapture.CliquerAuPointeur(cabinet.Ecran.Toile.worldCamera, Commande(cabinet, FenetreDeBataille.MENER) ?? throw Faux("« " + FenetreDeBataille.MENER + " » ne se presse pas")); for (var e = AttentesDeCapture.Jusqua(() => SceneManager.GetActiveScene().name == ChampDeBataille.SCENE, () => "le champ ne s'ouvre pas"); e.MoveNext();) yield return null; }
            else { essai.Port = Port; EssaiDeBataille.Voulu = essai; SceneManager.LoadScene(ChampDeBataille.SCENE); }
            yield return null; for (var e = Dresse(); e.MoveNext();) yield return null; if (menee != null && champ.Bataille.Identifiant != menee) throw Faux("la carte ouvre la bataille " + menee + ", le champ montre la " + champ.Bataille.Identifiant);
            var b = Lue(); if (b.Etat != BatailleLue.EN_COURS || b.Camps[champ.Camp].Maison != champ.Dossier.Maison) throw Faux("la bataille est « " + b.Etat + " »"); if (!champ.Meneur.EnPause || champ.Armees.Film.Temps > 0) throw Faux("le combat commence sans le joueur"); Compter(b);
        }
        // « Confier au capitaine » : il reprend la main, et le monde le sait.
        internal static IEnumerator Confier()
        {
            for (var e = Presser(BarreDesOrdres.CONFIER); e.MoveNext();) yield return null; for (var e = AttentesDeCapture.Jusqua(() => !champ.Menee, () => "le capitaine ne reprend pas la bataille"); e.MoveNext();) yield return null; if (Lue().Camps[champ.Camp].DuJoueur) throw Faux("le monde la dit encore menée par le joueur");
        }
        // Joue jusqu'à la fin. Rend la bataille telle que le monde la dit : ce que l'écran écrit de ses pertes est ce qu'il compte.
        internal static IEnumerator Finir(Action<BatailleLue> rendre)
        {
            for (var e = Presto(() => champ.Meneur.Finie, "la bataille ne finit pas"); e.MoveNext();) yield return null; for (var e = AttentesDeCapture.Jusqua(() => poste.Fin != null, () => "la fin ne se dit pas"); e.MoveNext();) yield return null;
            var b = Lue(); if (b.Etat != BatailleLue.FINIE || b.Issue == null) throw Faux("le monde ne la dit pas finie"); Compter(b); string ecrit = string.Join(" / ", DefautsDeLEcran.Textes(poste.Fin.Cadre).Select(t => t.text));
            foreach (var c in b.Camps) foreach (long n in new[] { c.Bilan.Morts, c.Bilan.Blesses, c.Bilan.Fuyards }) if (!ecrit.Contains(TexteDuMonde.Nombre(n))) throw Faux("la fin ne dit pas « " + n + " » : « " + ecrit + " »");
            Debug.Log("CAPTURE bataille : finie au pas " + b.Issue.Pas + " par « " + b.Issue.Regle + " », vainqueur " + b.Issue.Vainqueur + " ; « " + ecrit + " »"); rendre(b);
        }
        // « Revenir à la carte », pressé sous le bilan : elle s'ouvre sur la terre où l'on s'est battu, et sa fenêtre dit les mêmes pertes. Rend la bataille.
        internal static IEnumerator RevenirALaCarte(Action<EngagementLu> rendre)
        {
            long id = champ.Bataille.Identifiant; for (var e = Presser(FinDeBataille.CARTE, poste.Fin.Cadre); e.MoveNext();) yield return null; for (var e = ALaCarte(); e.MoveNext();) yield return null; var (carte, cabinet, _) = ScenarioAccueil.Lire(); var fenetre = cabinet.Ecran.Bataille;
            for (var e = AttentesDeCapture.Jusqua(() => fenetre.Montree == id, () => "la fenêtre montre la bataille " + fenetre.Montree + ", pas la " + id); e.MoveNext();) yield return null; var b = Engagee(id); Vector2 ou = SurLaCarte(carte, b); if (Vector2.Distance(carte.Vue.Vise, ou) > DEMI_KM) throw Faux("la carte revient à " + carte.Vue.Vise + ", la bataille était en " + ou);
            for (var e = Attendre(3); e.MoveNext();) yield return null; if (b.Etat != EngagementLu.FINIE) throw Faux("la bataille est « " + b.Etat + " »"); Ecrite(cabinet, "le bilan", b.Camps.SelectMany(c => new[] { c.Hommes, c.Bilan.Morts, c.Bilan.Blesses, c.Bilan.Fuyards, c.Bilan.Restent })); rendre(b);
        }
        // Attend la carte d'un joueur qui a déjà son pays.
        internal static IEnumerator ALaCarte()
        {
            for (var e = AttentesDeCapture.Jusqua(() => SceneManager.GetActiveScene().name == OuvertureDeLaCarte.SCENE && !Object.FindObjectsByType<TransitionDeVue>(FindObjectsSortMode.None).Any(t => t.EnCours), () => "la carte ne revient pas"); e.MoveNext();) yield return null; for (var e = ScenarioAccueil.SuivreLaCarte(false); e.MoveNext();) yield return null;
        }

        // ---------- Le monde ----------

        internal static void Epreuve() { InputSystem.settings.backgroundBehavior = InputSettings.BackgroundBehavior.IgnoreFocus; InputSystem.settings.editorInputBehaviorInPlayMode = InputSettings.EditorInputBehaviorInPlayMode.AllDeviceInputAlwaysGoesToGameView; } // une épreuve sans fenêtre n'a jamais le focus
        internal static BatailleLue Lue() { long id = champ.Bataille.Identifiant; var l = Task.Run(() => { using (var c = new ClientBataille(Port, DELAI)) return c.Lire(id); }).GetAwaiter().GetResult(); return l.Presente ? l.Donnees : throw Faux(l.Absence); }

        // Les hommes que l'on voit, debout, tombés et partis, sont ceux que le monde compte au pas montré.
        internal static void Compter(BatailleLue b)
        {
            var film = champ.Armees.Film; var p = b.Deroulement[film.Temps >= film.Fin ? film.Dernier : film.Intervalle]; for (int i = 0; i < p.Troupes.Length; i++) { var vu = champ.Armees.Hommes.Compter(i); var e = p.Troupes[i]; if (vu != (e.Hommes, e.Morts + e.Blesses, e.Fuyards)) throw Faux("troupe " + i + " : " + vu + " à l'écran, " + (e.Hommes, e.Morts + e.Blesses, e.Fuyards) + " au monde"); }
        }

        // ---------- L'écran ----------

        // Une caméra ne voit pas une toile posée sur l'écran. La vitre, loin du monde, ne montre donc que la toile, et derrière elle ce que rend la caméra du champ : une photo d'elle est ce que le joueur a sous les yeux, le champ adouci d'une image à l'autre et les lettres nettes.
        internal static void Vitrer()
        {
            if (vu == null) { vu = new RenderTexture(LARGE, HAUT, 24) { name = "Le champ" }; photo = new RenderTexture(LARGE, HAUT, 24) { name = "L'écran du joueur" }; }
            Vue.targetTexture = vu; Vue.aspect = (float)LARGE / HAUT; vitre = new GameObject("Vitre").AddComponent<Camera>(); vitre.transform.position = Vector3.down * 50000; vitre.clearFlags = CameraClearFlags.SolidColor; vitre.backgroundColor = Color.black; vitre.nearClipPlane = 1; vitre.farClipPlane = 200; vitre.depth = Vue.depth + 1; vitre.targetTexture = photo; vitre.aspect = Vue.aspect; var reglage = vitre.GetUniversalAdditionalCameraData(); reglage.antialiasing = AntialiasingMode.None; reglage.renderPostProcessing = false; reglage.renderShadows = false;
            poste.Toile.renderMode = RenderMode.ScreenSpaceCamera; poste.Toile.worldCamera = vitre; poste.Toile.planeDistance = 100; var fond = Pieces.Couvrir(poste.Toile.transform, "Le champ vu").gameObject.AddComponent<RawImage>(); fond.texture = vu; fond.raycastTarget = false; fond.transform.SetAsFirstSibling();
        }

        // Attend que le champ se dresse et que le voile se lève, au format de la photo.
        internal static IEnumerator Dresse()
        {
            for (var a = Jusqua(50, () => { champ = Object.FindFirstObjectByType<ChampDeBataille>(); if (champ != null && champ.Absence != null) throw Faux(champ.Absence); return champ != null && champ.Main != null; }, () => "le champ ne se dresse pas"); a.MoveNext();) yield return null;
            poste = champ.GetComponent<PosteDeLaBataille>(); Vitrer();
            champ.SePlacer(true); Etat(Vector2.one * -1, false); for (var a = AttentesDeCapture.Jusqua(() => !poste.Voilee, () => "le voile ne se lève pas"); a.MoveNext();) yield return null;
        }
        internal static IEnumerator Jusqua(double secondes, Func<bool> fini, Func<string> sinon) { double borne = Time.realtimeSinceStartupAsDouble + secondes; while (!fini()) { if (Time.realtimeSinceStartupAsDouble > borne) throw Faux(sinon() + " en " + secondes + " s"); yield return null; } }
        internal static IEnumerator Attendre(float secondes) { float fin = Time.realtimeSinceStartup + secondes; for (int i = 0; i < 20 || Time.realtimeSinceStartup < fin; i++) yield return null; }

        // Joue la bataille aussi vite que le monde répond, jusqu'à ce que `vrai` ; et `duree` secondes de bataille à l'allure ordinaire.
        internal static IEnumerator Presto(Func<bool> vrai, string sinon) { champ.Meneur.Reprendre(); champ.Meneur.Vitesse = 8; for (var a = Jusqua(50, () => { for (int k = 0; k < 12 && !vrai(); k++) champ.Meneur.Pas(0.1f, Time.realtimeSinceStartupAsDouble); return vrai(); }, () => sinon + " (pas " + champ.Armees.Film.Dernier + ")"); a.MoveNext();) yield return null; champ.Meneur.Vitesse = 1; }
        internal static IEnumerator Jouer(double duree) { double fin = champ.Armees.Film.Temps + duree; champ.Meneur.Vitesse = 2; for (var a = Jusqua(40, () => champ.Armees.Film.Temps >= fin || champ.Meneur.Finie, () => "la bataille n'avance pas"); a.MoveNext();) yield return null; champ.Meneur.Vitesse = 1; }

        // La plus grosse mêlée de piétons, vue de cette distance, `cote` degrés à côté de l'axe des siens.
        internal static void Regarder(float distance, float cote)
        {
            var vues = champ.Armees.Scene.Vues; var m = Enumerable.Range(0, vues.Count).Where(i => vues[i].attitude == Attitude.Melee && champ.Main.ALui(i)).OrderByDescending(i => vues[i].hommes).ToList(); if (m.Count == 0) throw Faux("aucune des siennes ne se bat"); var v = vues[m[0]]; float2 vers = v.cible >= 0 ? math.normalizesafe(vues[v.cible].centre - v.centre, v.face) : v.face, ou = v.centre + vers * (v.profondeur / 2); champ.Oeil.Aller(new Vector2(ou.x, ou.y), math.degrees(math.atan2(vers.x, vers.y)) + cote, distance, true, 0);
        }

        // La souris quitte l'écran : ce qu'elle désignait ne se nomme plus sur la photo.
        internal static IEnumerator Poser(float secondes) { Etat(Vector2.one * -1, false); for (var e = Attendre(secondes); e.MoveNext();) yield return null; Lisible(); }
        // Ce que le joueur a sous les yeux se lit en entier : aucune commande muette ou sans icône, aucun texte hors de sa boîte, aucun identifiant du monde.
        internal static void Lisible() => Lisible(poste.Toile.transform, "l'écran du champ", new[] { champ.Dossier.Maison, champ.Dossier.Pays(0), champ.Dossier.Pays(1) }.Where(i => !string.IsNullOrEmpty(i)).ToArray());

        // ---------- La souris ----------

        internal static Vector2 Sol(float2 p) { var e = Vue.WorldToScreenPoint(new Vector3(p.x, champ.Terrain.Hauteur(p.x, p.y), p.y)); return e.z > 0 ? new Vector2(e.x, e.y) : throw Faux("le point " + p + " est derrière la caméra"); }
        // Où la souris montre cet ouvrage au joueur : un point de sa crête ou de son passage que rien ne lui cache, ni maison, ni pièce de l'écran.
        internal static Vector2 Sur(OuvrageVise v)
        {
            var murs = champ.Main.Murs; var points = new List<Vector3>(); if (v.EstUnPan) { var p = murs.Place.Pans[v.Rang]; for (int k = 0; k <= 20; k++) { float s = p.Longueur * (0.5f + (k % 2 == 0 ? -k : k + 1) * 0.022f); var o = p.Ou(s, Ouvrages.EPAISSEUR / 2); points.Add(new Vector3(o.x, champ.Terrain.Faite(o.x, o.y), o.y)); } } else { var q = murs.Place.Portes[v.Rang]; for (int k = 0; k <= 8; k++) { var o = q.Milieu - q.Dehors * (k * 0.8f - 2); points.Add(new Vector3(o.x, champ.Terrain.Faite(o.x, o.y) - 0.2f, o.y)); } }
            foreach (var p in points) { var e = Vue.WorldToScreenPoint(p); if (e.z > 0 && Libre(e) && Montre(e) == v) return e; } throw Faux("rien ne montre " + ReperesDeLaPlace.Nom(v) + " depuis cette vue");
        }
        // Ce qu'un clic droit y viserait : l'ouvrage sous la souris, ou celui où se tient la troupe qu'elle montre.
        static OuvrageVise Montre(Vector2 ecran) { int t = champ.Main.SousLaSouris(ecran); if (t < 0) return champ.Main.Ouvrage(ecran); var vue = champ.Armees.Scene.Vues[t]; return (champ.Main.ALui(t) || champ.Main.Murs.Assaille) && vue.lieu == LieuDeTroupe.Mur ? OuvrageVise.Pan(vue.pan) : default; }
        // Aucune pièce de l'écran n'est là.
        static bool Libre(Vector2 ecran) { if (ecran.x < 4 || ecran.y < 4 || ecran.x > LARGE - 4 || ecran.y > HAUT - 4) return false; var sous = new List<RaycastResult>(); EventSystem.current.RaycastAll(new PointerEventData(EventSystem.current) { position = ecran }, sous); return sous.Count == 0; }
        // Où la souris montre le sol à moins de `pres` mètres de là, entre les maisons.
        internal static Vector2 SurLeSol(float2 la, float pres)
        {
            for (int k = 0; k < 400; k++) { float r = pres * math.sqrt(k / 400f), a = k * 2.399963f; float2 p = la + r * new float2(math.cos(a), math.sin(a)); if (champ.Terrain.Faite(p.x, p.y) > champ.Terrain.Hauteur(p.x, p.y) + 0.3f) continue; var e = Vue.WorldToScreenPoint(new Vector3(p.x, champ.Terrain.Hauteur(p.x, p.y), p.y)); if (e.z > 0 && Libre(e) && champ.Main.SousLaSouris(e) < 0 && champ.Main.Ouvrage(e).Rien && champ.Oeil.SousLaSouris(e, out var vu) && math.distance(new float2(vu.x, vu.z), p) < 1.5f) return e; } throw Faux("le sol ne se voit pas à " + pres + " m de " + la);
        }

        internal static Vector2 Vers(Vector2 p) => new Vector2(Mathf.Clamp(p.x, 4, LARGE - 4), Mathf.Clamp(p.y, 4, HAUT - 4));
        internal static IEnumerable<Vector2> Hommes(int troupe) { var h = champ.Armees.Hommes; for (int p = 0; p < h.Debout(troupe); p += 6) { var ou = h.Tous[h.Homme(troupe, p)].ou; yield return Sol(ou); } }

        internal static void Etat(Vector2 ou, bool presse, MouseButton bouton = MouseButton.Left) { var e = new MouseState { position = ou }; InputSystem.QueueStateEvent(Mouse.current ?? InputSystem.AddDevice<Mouse>(), presse ? e.WithButton(bouton) : e); }
        // La molette, tournée d'autant de crans sans que la main bouge : le premier cran prend ce que la souris montre là, et ce qui glisse ensuite sous elle n'y change rien.
        internal static IEnumerator Rouler(Vector2 ici, int crans)
        {
            for (int k = 0; k < 4; k++) { Etat(ici, false); yield return null; } for (int c = 0; c < crans; c++) { InputSystem.QueueStateEvent(Mouse.current, new MouseState { position = ici, scroll = new Vector2(0, 120) }); yield return null; for (int k = 0; k < 4; k++) { Etat(ici, false); yield return null; } } for (var e = Attendre(1); e.MoveNext();) yield return null;
        }
        // Le bouton du milieu tenu, la main descend d'autant de points : la caméra se penche sur ce qu'elle regarde.
        internal static IEnumerator Pencher(float points)
        {
            var ici = new Vector2(LARGE, HAUT) / 2; for (int k = 0; k < 3; k++) { Etat(ici, false); yield return null; } for (int k = 0; k < 12; k++) { ici.y -= points / 12; InputSystem.QueueStateEvent(Mouse.current, new MouseState { position = ici, delta = new Vector2(0, -points / 12) }.WithButton(MouseButton.Middle)); yield return null; } for (int k = 0; k < 3; k++) { Etat(ici, false); yield return null; } for (var e = Attendre(1); e.MoveNext();) yield return null;
        }
        internal static IEnumerator Survoler(Func<Vector2> cible) { for (int i = 0; i < 4; i++) { Etat(cible(), false); yield return null; } }
        internal static IEnumerator Cliquer(Func<Vector2> cible, MouseButton bouton = MouseButton.Left) { foreach (bool presse in new[] { false, true, false }) for (int i = 0; i < 3; i++) { Etat(cible(), presse, bouton); yield return null; } }
        internal static IEnumerator Tirer(Func<Vector2> de, Func<Vector2> a, MouseButton bouton)
        {
            for (int i = 0; i < 3; i++) { Etat(de(), false); yield return null; } for (int i = 0; i <= 14; i++) { Etat(Vector2.Lerp(de(), a(), Mathf.Clamp01((i - 1) / 12f)), true, bouton); yield return null; } for (int i = 0; i < 3; i++) { Etat(a(), false); yield return null; }
        }
        // Le milieu d'une pièce de l'écran, là où la souris la touche.
        internal static Vector2 Milieu(RectTransform piece) { Canvas.ForceUpdateCanvases(); var coins = new Vector3[4]; piece.GetWorldCorners(coins); return RectTransformUtility.WorldToScreenPoint(vitre, (coins[0] + coins[2]) / 2); }
        // Prend une troupe en cliquant sa carte, au bas de l'écran. Celle qu'on tient déjà ne se reprend pas : deux clics de suite prendraient toutes celles de son arme.
        internal static IEnumerator Prendre(int troupe)
        {
            if (champ.Main.Choisies.SequenceEqual(new[] { troupe })) yield break; string nom = MotsDeBataille.Arme(champ.Bataille.Troupes[troupe].Arme) + " " + troupe; var carte = poste.Cartes.Cadre.GetComponentsInChildren<RectTransform>().Single(r => r.name == nom); for (var c = Cliquer(() => Milieu(carte)); c.MoveNext();) yield return null; if (!champ.Main.Choisies.SequenceEqual(new[] { troupe })) throw Faux("un clic sur la carte « " + nom + " » prend " + string.Join(", ", champ.Main.Choisies));
        }
        // Donne un ordre à la troupe `troupe`, d'un clic droit là, et rend par `recu` ce que le monde en a inscrit : un seul ordre, le sien, au nom du joueur.
        internal static IEnumerator Ordonner(int troupe, Func<Vector2> la, Action<OrdreInscrit> recu)
        {
            for (var p = Prendre(troupe); p.MoveNext();) yield return null; int avant = Lue().Ordres.Count; for (var c = Cliquer(la, MouseButton.Right); c.MoveNext();) yield return null; BatailleLue b = null; for (var a = AttentesDeCapture.Jusqua(() => { b = Lue(); return b.Ordres.Any(o => o.DuJoueur && b.Ordres.ToList().IndexOf(o) >= avant); }, () => "le monde n'a reçu aucun ordre pour la troupe " + troupe); a.MoveNext();) yield return null;
            var neufs = b.Ordres.Skip(avant).Where(o => o.DuJoueur).ToArray(); if (neufs.Length != 1 || neufs[0].Troupe != troupe) throw Faux("le monde a inscrit " + string.Join(", ", neufs.Select(o => o.Troupe + " " + o.Ordre)) + " pour la troupe " + troupe); recu(neufs[0]);
        }
        internal static IEnumerator Presser(string nom, Component dans = null)
        {
            var tous = (dans != null ? dans : poste.Toile).GetComponentsInChildren<Button>(); var b = tous.Where(x => x.name == nom).ToArray(); if (b.Length != 1) throw Faux("« " + nom + " » : " + b.Length + " commandes parmi " + string.Join(", ", tous.Select(x => x.name))); if (!b[0].interactable) throw Faux("« " + nom + " » est inactif");
            for (var c = Cliquer(() => Milieu((RectTransform)b[0].transform)); c.MoveNext();) yield return null;
        }
    }
}
