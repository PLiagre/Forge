using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using Forge.Pont;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface.Editor
{
    // Relit et dessine ce qu'un monde qui a vécu répond aux écrans, jour après jour : une sorte, une clé ou une valeur que les réponses figées des tests ne portent pas y éteint un écran, et se voit
    // ici ; un refus que l'écran tait au joueur, aussi. Chaque fichier du dossier est un jour de la partie de la Savoie : les réponses du service rangées comme celles de `partie-savoie.json`, plus ses alertes, les provinces (`provinces`) et les
    // pages des autres pays (`des_pays`), des vassaux (`des_vassal`) et des personnes (`des_personne`). `jeu/joueur_au_hasard.py --reponses <dossier>` les écrit.
    // Unity -batchmode -executeMethod Forge.Interface.Editor.RelectureDuMonde.Relire -forgeReponses <dossier absolu>
    public static class RelectureDuMonde
    {
        const int LARGEUR = 1920, HAUTEUR = 1080, PAYS_DESSINES = 6; const string PAGE = "page_";
        static readonly Regex Nombres = new Regex(@"[\d  .,]*\d");
        static readonly SortedDictionary<string, (int fois, string premier)> fautes = new SortedDictionary<string, (int fois, string premier)>(StringComparer.Ordinal); static int lues, dessinees; static string jour;

        public static void Relire()
        {
            var a = Environment.GetCommandLineArgs(); int i = Array.IndexOf(a, "-forgeReponses"); string dossier = i >= 0 && i + 1 < a.Length ? a[i + 1] : throw new ArgumentException("-forgeReponses <dossier absolu> manque");
            var fichiers = Directory.GetFiles(dossier, "*.json").OrderBy(f => f, StringComparer.Ordinal).ToList(); fautes.Clear(); lues = dessinees = 0;
            Application.logMessageReceived += Tu; foreach (string f in fichiers) { jour = Path.GetFileNameWithoutExtension(f); try { UnJour(LecteurJson.LireObjet(File.ReadAllText(f))); } catch (Exception e) { Faute("le jour entier", e.ToString()); } }
            foreach (var f in fautes) Debug.LogWarning("RELECTURE : " + f.Value.fois + " fois, d'abord " + f.Value.premier + " : " + f.Key);
            Debug.Log("RELECTURE : " + fichiers.Count + " jours, " + lues + " réponses lues, " + dessinees + " écrans dessinés, " + fautes.Count + " défauts"); EditorApplication.Exit(fichiers.Count == 0 || fautes.Count > 0 ? 1 : 0);
        }

        static void Tu(string dit, string pile, LogType sorte) { if (dit.Contains("gardé au journal") || dit.StartsWith("TexteDuMonde : absence", StringComparison.Ordinal)) Faute("tu au joueur", dit); }
        // Le même défaut se compte une fois, quels que soient ses nombres.
        static void Faute(string ou, string quoi) { string cle = ou + " : " + Nombres.Replace(quoi, "#"); fautes[cle] = fautes.TryGetValue(cle, out var vu) ? (vu.fois + 1, vu.premier) : (1, jour + " (" + quoi.Replace("\n", " ") + ")"); }
        static void Lue<T>(string quoi, Lecture<T> lecture) where T : class { lues++; if (!lecture.Presente) Faute("réponse refusée, " + quoi, lecture.Absence); }
        static Dictionary<string, object> Objet(object o) => (Dictionary<string, object>)o;

        static void UnJour(Dictionary<string, object> d)
        {
            const string MAISON = PartieFigee.SAVOIE; string J(string cle) => PartieFigee.Ecrire(d[cle]); var provinces = Objet(d["provinces"]);
            // Les pages qui regardent quelqu'un : la page, puis chacun de ses sujets et ce que le monde en dit.
            var desAutres = new[] { PageServie.PAYS, PageServie.INTRIGUER, PageServie.VASSAL, PageServie.PERSONNE }.ToDictionary(page => page, page => d.TryGetValue("des_" + page, out var sujets) ? Objet(sujets) : new Dictionary<string, object>()); var desPays = desAutres[PageServie.PAYS];
            Lue("pays", ClientPays.Relire(J("pays"), MAISON)); Lue("terres du pays", ClientPays.RelireTerres(J("pays"), MAISON)); Lue("gestes du pays", ClientPays.RelireGestes(J("pays"), MAISON)); Lue("maison", ClientMaison.RelireComptes(J("maison"), MAISON)); Lue("ordres", ClientGuerre.RelireOrdres(J("ordres"), MAISON));
            Lue("alertes", ClientAlertes.Relire(J("alertes"), MAISON)); Lue("registre", ClientRegistre.Relire(J("registre"), MAISON)); Lue("temps", ClientTemps.Relire(J("temps"))); Lue("décisions", ClientPage.RelireDecisions(J("decisions"), MAISON)); Lue("affaires de guerre", ClientAffaires.Relire(J("guerres"))); Lue("guerres", ClientGuerre.RelireGuerres(J("guerres"))); Lue("commerce", ClientCommerce.Relire(J("commerce"), MAISON));
            foreach (string cle in d.Keys.Where(k => k.StartsWith(PAGE, StringComparison.Ordinal))) Lue("page " + cle.Substring(PAGE.Length), ClientPage.Relire(J(cle), MAISON, cle.Substring(PAGE.Length)));
            foreach (var page in desAutres) foreach (var p in page.Value) Lue("page " + page.Key + " d'un autre", ClientPage.Relire(PartieFigee.Ecrire(p.Value), MAISON, page.Key, p.Key)); foreach (var p in provinces) Lue("province", ClientProvince.Relire(PartieFigee.Ecrire(p.Value), long.Parse(p.Key)));

            // Une cellule à quatre chiffres se lirait comme une année.
            string[] identifiants = desAutres.Values.SelectMany(sujets => sujets.Keys).Append(MAISON).Concat(provinces.Keys.Where(c => c.Length > 4)).ToArray(); d[PAGE + PageServie.PAYS] = desPays.Values.First();
            var etat = new EtatDuPays { LireLeNom = PartieFigee.NomDuLieu }; etat.Lire(PartieFigee.Lire(PartieFigee.Lecture(fige => { fige.Clear(); foreach (var p in d) fige[p.Key] = p.Value; })), PartieFigee.Carte(), PartieFigee.Armees());
            Lecture<PageServie> Page(string nom, string sujet) => sujet != null ? ClientPage.Relire(PartieFigee.Ecrire(desAutres[nom][sujet]), MAISON, nom, sujet) : PartieFigee.PageDe(d, nom, sujet); var main = new MainDuJoueur { Page = Page };
            void Dessiner(string quoi, Action<RectTransform> ecrire)
            {
                EditorSceneManager.NewScene(NewSceneSetup.EmptyScene); var camera = new GameObject("Caméra").AddComponent<Camera>(); var cible = new RenderTexture(LARGEUR, HAUTEUR, 0); camera.targetTexture = cible;
                var toile = new GameObject("Relecture", typeof(RectTransform), typeof(Canvas), typeof(GraphicRaycaster)); var canvas = toile.GetComponent<Canvas>(); canvas.renderMode = RenderMode.ScreenSpaceCamera; canvas.worldCamera = camera; canvas.planeDistance = 1; Canvas.ForceUpdateCanvases(); dessinees++;
                try { ecrire((RectTransform)toile.transform); foreach (string defaut in DefautsDeLEcran.Tous(toile.transform, identifiants)) Faute(quoi, defaut); } catch (Exception e) { Faute(quoi, e.ToString()); }
                camera.targetTexture = null; UnityEngine.Object.DestroyImmediate(toile); UnityEngine.Object.DestroyImmediate(cible);
            }
            void Volet(string quoi, Page page) { for (int o = 0; o < page.Onglets.Count; o++) { int onglet = o; Dessiner(quoi + " / " + page.Onglets[o].Nom, toile => { var volet = new Volet(toile, new[] { page }); volet.Montrer(page); volet.Choisir(onglet); }); } }
            var pages = new PagesDuPays(etat, main); foreach (var page in pages.Pages) Volet("page " + page.Nom, page); foreach (var page in desAutres) foreach (string sujet in page.Key == PageServie.PAYS ? page.Value.Keys.Take(PAYS_DESSINES) : page.Value.Keys) Volet("page " + page.Key + " d'un autre", pages.Regarder(page.Key, sujet));
            foreach (var p in provinces) Volet("province", UneProvince(p.Key, p.Value, etat, main));
            foreach (var decision in etat.Decisions.Decisions) { string quoi = "décision " + string.Join(" ", decision.Cle.Split(':').Take(2)); Dessiner(quoi, toile => { var f = new FenetreAChoix(toile, etat, main); f.Decider(decision.Cle); foreach (string coupe in DefautsDeLEcran.Coupes(f.Cadre)) Faute(quoi, "mot coupé : " + coupe); }); }
            Dessiner("bandeau et alertes", toile => { new BandeauDuMonde(toile, etat, main).Afficher(Color.gray); new RangeeDAlertes(toile, etat, main, null).Afficher(0); });
        }

        static Page UneProvince(string cellule, object document, EtatDuPays etat, MainDuJoueur main)
        {
            var lecture = new LectureDeProvince((c, m) => ClientProvince.Relire(PartieFigee.Ecrire(document), c)); lecture.Choisir(long.Parse(cellule)); PartieFigee.Attendre(() => { lecture.Pas(PartieFigee.SAVOIE, 0); return lecture.Montree != null || lecture.Absence != null; });
            return new PageDeProvince(etat, main, lecture, _ => "montagne", _ => Color.gray).Page;
        }
    }
}
