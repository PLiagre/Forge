using System; using Object = UnityEngine.Object;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using System.Threading.Tasks;
using Forge.Interface.Editor;
using Forge.Pont;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;

namespace Forge.Interface.Tests
{
    // Les écrans du pays, remplis d'une partie entière telle que le vrai service la rend, sans carte ni service : ce qu'ils écrivent vient d'elle, et chaque ordre qui
    // en part est relu comme le monde le lirait.
    public sealed class EcransDuPaysTests
    {
        const string SAVOIE = PartieFigee.SAVOIE, FRANCE = PartieFigee.FRANCE; const long CHAMBERY = PartieFigee.CHAMBERY, PARIS = 10322; const string REFUS = "votre pays n'en a pas les moyens", PLUS_LONG_CHEF = "Muircheartach Bachach Ó Conchobhair Sligigh";
        static readonly string[] IDENTIFIANTS = { SAVOIE, FRANCE, "puissance-20", "plausible-10434-0", "10433", "10434", "10322" };
        GameObject objet; RectTransform toile; Camera camera; RenderTexture ecran; MainDuJoueur main; RecuIntention recu; readonly List<string> ordres = new List<string>(), pagesOuvertes = new List<string>(), voisins = new List<string>(), decidees = new List<string>(); readonly List<long> vues = new List<long>(), gardees = new List<long>(); readonly List<GameObject> aJeter = new List<GameObject>();
        int taille; float volume; bool tailleReglee, volumeRegle;
        const string CLE_DE_LA_TAILLE = "forge.interface.taille", CLE_DU_VOLUME = "forge.volume";

        [SetUp] public void Ouvrir()
        {
            tailleReglee = PlayerPrefs.HasKey(CLE_DE_LA_TAILLE); taille = PlayerPrefs.GetInt(CLE_DE_LA_TAILLE, 100); volumeRegle = PlayerPrefs.HasKey(CLE_DU_VOLUME); volume = AudioListener.volume; PlayerPrefs.DeleteKey(CLE_DE_LA_TAILLE); Oublier();
            camera = new GameObject("Caméra de contrôle").AddComponent<Camera>(); ecran = new RenderTexture(1920, 1080, 0); camera.targetTexture = ecran; aJeter.Add(camera.gameObject);
            objet = new GameObject("Toile de contrôle", typeof(RectTransform), typeof(Canvas), typeof(GraphicRaycaster)); var canvas = objet.GetComponent<Canvas>(); canvas.renderMode = RenderMode.ScreenSpaceCamera; canvas.worldCamera = camera; canvas.planeDistance = 1; toile = (RectTransform)objet.transform; aJeter.Add(objet); Canvas.ForceUpdateCanvases();
            recu = RecuIntention.AccepteeAu(60); main = new MainDuJoueur { Depot = new Depot(json => { lock (ordres) ordres.Add(json); return recu; }, () => SAVOIE), Page = PartieFigee.Page, Ouvrir = Inscrire, Regarder = (page, maison) => voisins.Add(maison), Decider = decidees.Add, Voir = vues.Add, Garder = gardees.Add };
        }
        // Une page demandée s'inscrit avec l'onglet qu'on lui demande.
        void Inscrire(string page, string onglet) => pagesOuvertes.Add(onglet == null ? page : page + " / " + onglet);
        [TearDown] public void Fermer()
        {
            camera.targetTexture = null; foreach (var o in aJeter) if (o != null) Object.DestroyImmediate(o); aJeter.Clear(); Object.DestroyImmediate(ecran); ordres.Clear(); pagesOuvertes.Clear(); voisins.Clear(); decidees.Clear(); vues.Clear(); gardees.Clear(); Oublier();
            if (tailleReglee) PlayerPrefs.SetInt(CLE_DE_LA_TAILLE, taille); else PlayerPrefs.DeleteKey(CLE_DE_LA_TAILLE); if (volumeRegle) PlayerPrefs.SetFloat(CLE_DU_VOLUME, volume); else PlayerPrefs.DeleteKey(CLE_DU_VOLUME); AudioListener.volume = volume;
        }
        // Une décision déjà ouverte d'elle-même se retient d'un écran à l'autre : chaque test repart sans.
        static void Oublier() => ((HashSet<string>)typeof(EcranDuPays).GetField("ouvertes", BindingFlags.NonPublic | BindingFlags.Static).GetValue(null)).Clear();

        // --- Les aides -----------------------------------------------------------------------------------------------------------------------------

        static Dictionary<string, object> Objet(object o, params string[] chemin) { foreach (string cle in chemin) o = ((Dictionary<string, object>)o)[cle]; return (Dictionary<string, object>)o; }
        static List<object> Liste(object o, string cle) => (List<object>)((Dictionary<string, object>)o)[cle];
        Volet Montrer(Page page, int onglet = 0) { var volet = new Volet(toile, new[] { page }); main.Recrire = volet.Recrire; main.Onglet = volet.Choisir; volet.Montrer(page); volet.Choisir(onglet); return volet; }
        Volet Page(EtatDuPays etat, string nom, int onglet = 0) => Montrer(new PagesDuPays(etat, main).Pages.First(p => p.Nom == nom), onglet);
        void Cliquer(string nom) { var b = JugesDeLEcran.Commande(toile, nom); Assert.That(b.interactable, Is.True, "« " + nom + " » est éteint : " + b.GetComponent<Infobulle>().Phrase); b.onClick.Invoke(); }
        // Le clic qui ouvre ou referme une liste de la page, puis la page récrite.
        void Deplier(Volet volet, string nom) { Cliquer(nom); volet.Afficher(); }
        // Une commande éteinte qui dit pourquoi.
        void Eteinte(string nom, string raison) { var b = JugesDeLEcran.Commande(toile, nom); Assert.That(b.interactable, Is.False, "« " + nom + " » se laisse cliquer"); Assert.That(b.GetComponent<Infobulle>().Phrase, Does.Contain(MotsDuPays.Phrase(raison)), nom); }
        // Ce que le monde répond à qui voudrait bâtir là.
        static string Refus(string province, string nature) => (string)Liste(Objet(PartieFigee.Document("provinces-savoie"), province), "batiments").Select(b => Objet(b)).Single(b => (string)b["nature"] == nature)["refus"];
        bool Offerte(string nom) => toile.GetComponentsInChildren<Button>(false).Any(b => b.name == nom);
        Slider Curseur(string nom) => toile.GetComponentsInChildren<Slider>(false).Single(s => s.transform.parent.name == nom);
        // Les textes d'une ligne, de gauche à droite.
        string[] Ligne(string nom) => DefautsDeLEcran.Textes(toile).Where(t => t.transform.parent.name == nom).OrderBy(t => t.rectTransform.anchoredPosition.x).Select(t => t.text).ToArray();
        string Bulle(string nom) => toile.GetComponentsInChildren<Infobulle>(false).First(i => i.name == nom).Phrase;
        // L'ordre parti, et lui seul, une fois son reçu ramassé.
        Dictionary<string, object> Ordre() { PartieFigee.Attendre(() => { main.Depot.Pas(); return !main.Depot.EnVol; }); Assert.That(ordres.Count, Is.EqualTo(1), "un ordre attendu, " + ordres.Count + " partis"); var lu = LecteurJson.LireObjet(ordres[0]); ordres.Clear(); Assert.That(lu["maison"], Is.EqualTo(SAVOIE)); return lu; }
        // Cet ordre est de cette sorte, et porte ces valeurs.
        Dictionary<string, object> Parti(string type, params (string cle, object valeur)[] porte) { var o = Ordre(); Assert.That(o["type"], Is.EqualTo(type)); foreach (var (cle, valeur) in porte) Assert.That(o[cle], Is.EqualTo(valeur), type + " : " + cle); return o; }
        static void Clic(Component sur, PointerEventData.InputButton bouton) => ExecuteEvents.Execute(sur.gameObject, new PointerEventData(null) { button = bouton }, ExecuteEvents.pointerClickHandler);
        // Une partie dont le monde ne répond pas.
        static LecturePartie Muette() => PartieFigee.Lire(new LecturePartie(() => Lecture<MondeAvecMaisonLu>.Absent("le monde n'est pas joignable"), id => throw new InvalidOperationException(), () => Lecture<JouablesLus>.Absent("muet"), id => RecuIntention.Absente("muet")));

        // --- Les pages du volet --------------------------------------------------------------------------------------------------------------------

        // Celles du rail, puis celle d'un voisin, ce qu'on tente contre lui, celle d'un vassal et celle d'une des siennes.
        static IEnumerable<Page> Toutes(PagesDuPays pages) => pages.Pages.Append(pages.Regarder(PageServie.PAYS, PartieFigee.MILAN)).Append(pages.Regarder(PageServie.INTRIGUER, PartieFigee.MILAN)).Append(pages.Regarder(PageServie.VASSAL, PartieFigee.MOUDON)).Append(pages.Regarder(PageServie.PERSONNE, PartieFigee.BONNE));
        static IEnumerable<string> PAGES => Toutes(new PagesDuPays(new EtatDuPays(), new MainDuJoueur())).SelectMany(p => p.Onglets.Select(o => p.Nom + " / " + o.Nom));
        Volet PageNommee(EtatDuPays etat, string nom) { string[] deux = nom.Split(new[] { " / " }, StringSplitOptions.None); var page = Toutes(new PagesDuPays(etat, main)).First(p => p.Nom == deux[0]); return Montrer(page, page.Onglets.ToList().FindIndex(o => o.Nom == deux[1])); }

        [TestCaseSource(nameof(PAGES))] public void Une_page_pleine_tient_dans_ses_lignes(string nom)
        {
            var volet = PageNommee(PartieFigee.Etat(d => Objet(Liste(d["alertes"], "nouvelles")[0])["chez_vous"] = false), nom); Assert.That(volet.OngletMontre.Nom, Is.EqualTo(nom.Substring(nom.IndexOf('/') + 2))); Assert.That(DefautsDeLEcran.Textes(volet.Cadre).Count(), Is.GreaterThan(3), "la page n'écrit rien"); JugesDeLEcran.Juger(toile, IDENTIFIANTS);
            Assert.That(volet.Cadre.sizeDelta.y, Is.LessThanOrEqualTo(toile.rect.height - Volet.Y - Volet.BAS), "le volet sort de l'écran");
        }
        [TestCaseSource(nameof(PAGES))] public void Une_page_sans_pays_ou_sans_monde_le_dit(string nom)
        {
            var etat = new EtatDuPays(); etat.Lire(PartieFigee.Lire(PartieFigee.SansPays())); PageNommee(etat, nom); Assert.That(JugesDeLEcran.Montre(toile, AccueilDuPays.SANS_PAYS + "."), Is.True, string.Join(" | ", DefautsDeLEcran.Textes(toile).Select(t => t.text)));
            var muet = new EtatDuPays(); muet.Lire(Muette()); PageNommee(muet, nom); Assert.That(JugesDeLEcran.Montre(toile, BandeauDuMonde.PANNE + "."), Is.True);
        }

        [Test] public void La_page_du_pays_ecrit_ses_jauges_ses_reserves_et_ses_modificateurs()
        {
            var etat = PartieFigee.Etat(); Page(etat, PagesDuPays.PAYS); var p = etat.Pays; Assert.That(p.Jauges, Is.Not.Empty); Assert.That(p.Points, Is.Not.Empty); Assert.That(p.Poses, Is.Not.Empty);
            foreach (var j in p.Jauges.Values) Assert.That(Ligne(j.Nom), Is.EqualTo(new[] { j.Nom, MotsDuPays.Entier(j.Valeur) })); foreach (var x in p.Points.Values) Assert.That(Ligne(x.Nom), Is.EqualTo(new[] { x.Nom, MotsDuPays.Entier(x.Valeur), MotsDuPays.Signe(x.ParMois.Value) }));
            foreach (var m in p.Poses) Assert.That(Ligne(m.NomDeLaGrandeur), Is.EqualTo(new[] { m.NomDeLaGrandeur, MotsDuPays.PourCent(m.Valeur) })); Assert.That(Ligne("Compétences").Skip(1), Is.EquivalentTo(p.Competences.Values.Select(n => TexteDuMonde.Nombre(n)))); Assert.That(Ligne("Habitants")[1], Is.EqualTo(TexteDuMonde.Nombre(etat.Terres.Habitants)));
        }
        // Le chef se nomme, titre et terre au survol ; le plus long des noms tient dans sa ligne.
        [Test] public void Le_chef_du_pays_se_nomme()
        {
            Page(PartieFigee.Etat(), PagesDuPays.PAYS); Assert.That(Ligne("Chef"), Is.EqualTo(new[] { "Chef", "Amédée VIII de Savoie" })); Cliquer("Chef"); Assert.That(pagesOuvertes, Is.EqualTo(new[] { PagesDuPays.PAYS + " / " + PagesDuPays.FAMILLE }));
            foreach (var (servi, ecrit) in new[] { ("Dmitri, seigneur de la campagne de Pskov, à 72 km au sud-est", "Dmitri"), (PLUS_LONG_CHEF, PLUS_LONG_CHEF) })
            {
                Fermer(); Ouvrir(); Page(PartieFigee.Etat(d => Objet(d["maison"], "chef")["nom"] = servi), PagesDuPays.PAYS); Assert.That(Ligne("Chef")[1], Is.EqualTo(ecrit)); Assert.That(Bulle("Chef"), Does.Contain(servi)); Assert.That(DefautsDeLEcran.LibellesCoupes(toile), Is.Empty);
            }
            Fermer(); Ouvrir(); Page(PartieFigee.Etat(d => { Objet(d["maison"])["chef"] = null; Objet(d["maison"], "absents")["chef"] = "aucun chef connu"; }), PagesDuPays.PAYS); Assert.That(Ligne("Chef")[1], Is.EqualTo("non connu"));
        }

        [Test] public void Un_geste_du_pays_part_ou_dit_ce_qui_l_empeche()
        {
            var etat = PartieFigee.Etat(); Page(etat, PagesDuPays.PAYS); Assert.That(etat.Gestes.Gestes.Count, Is.GreaterThan(1)); foreach (var g in etat.Gestes.Gestes) { Assert.That(Bulle(g.Nom), Does.Match(@"Coûte : \d+ points? (de |d')\p{Lu}")); Cliquer(g.Nom); Parti("depenser_jauge", ("geste", g.Id)); }
            string premier = etat.Gestes.Gestes[0].Nom; Fermer(); Ouvrir(); Page(PartieFigee.Etat(d => { foreach (var g in Objet(d["pays"], "jauges", "gestes").Values) Objet(g)["refus"] = REFUS; }), PagesDuPays.PAYS); Eteinte(premier, REFUS);
        }

        const int GRENIER = 3; // l'onglet de l'économie qui tient le grain
        // Le grenier : ce que trente jours y ont changé est la somme de ses lignes.
        [Test] public void L_economie_ecrit_ce_que_le_grenier_a_change()
        {
            var etat = PartieFigee.Etat(); Page(etat, PagesDuPays.ECONOMIE, GRENIER); var f = PartieFigee.Flux; double reste = f.PreleveKg + f.RecuKg - f.DuEnvoyeKg - f.MangeEnRouteKg - f.RenduKg - (f.SalairesPayesKg ?? 0); Assert.That(reste, Is.Not.Zero);
            Assert.That(Ligne("Au grenier"), Is.EqualTo(new[] { MotsDuPays.Masse(etat.Grenier.Value), MotsDuPays.Flux(reste) })); Assert.That(Ligne("Prélevé sur vos terres")[1], Is.EqualTo(MotsDuPays.Flux(f.PreleveKg))); Assert.That(Ligne("Mangé en route")[1], Is.EqualTo(MotsDuPays.Flux(-f.MangeEnRouteKg)));
            foreach (var t in etat.Registre.Terres) Assert.That(Ligne(t.Nom), Is.EqualTo(new[] { t.Nom, MotsDuPays.Duree(t.ReserveJours) }));
        }
        // La glissière propose, le bouton ordonne : rien ne part avant lui, et l'ordre reçu la remet à ce que le monde sert.
        [Test] public void La_part_se_choisit_puis_se_fixe()
        {
            var etat = PartieFigee.Etat(); var volet = Page(etat, PagesDuPays.ECONOMIE, GRENIER); float servie = Mathf.Round((float)etat.Comptes.Part.Value * 100); Assert.That(Curseur("Part prélevée").value, Is.EqualTo(servie)); Assert.That(Offerte("Fixer la part"), Is.False);
            Curseur("Part prélevée").value = 12; volet.Afficher(); Assert.That(ordres, Is.Empty, "un ordre part au glissement"); Assert.That(JugesDeLEcran.Montre(toile, "Fixer à 12 %"), Is.True); Cliquer("Annuler"); volet.Afficher(); Assert.That(Curseur("Part prélevée").value, Is.EqualTo(servie));
            Curseur("Part prélevée").value = 12; volet.Afficher(); Cliquer("Fixer la part"); Parti("fixer_part", ("part", .12)); volet.Recrire(); volet.Afficher(); Assert.That(Offerte("Fixer la part"), Is.False, "l'ordre reçu, la glissière revient à la part servie");
        }
        [Test] public void Le_grenier_ne_s_ouvre_que_de_ce_qui_est_libre()
        {
            var etat = PartieFigee.Etat(); var volet = Page(etat, PagesDuPays.ECONOMIE, GRENIER); var c = Curseur("Grain à rendre"); Assert.That(c.maxValue, Is.EqualTo((float)etat.Ordres.Levee.GrainLibreKg)); Assert.That(c.value, Is.Zero); Assert.That(Offerte("Ouvrir le grenier"), Is.False);
            c.value = 250000; volet.Afficher(); Cliquer("Ouvrir le grenier"); Parti("ouvrir_grenier", ("kg", 250000));
        }

        [Test] public void Les_terres_sont_celles_du_registre()
        {
            var etat = PartieFigee.Etat(); var r = etat.Registre; Assert.That(r.Terres, Is.Not.Empty); Page(etat, PagesDuPays.TERRES); foreach (var t in r.Terres) Assert.That(Ligne(t.Nom), Is.EqualTo(new[] { t.Nom, TexteDuMonde.Nombre(t.Habitants), MotsDuPays.Duree(t.ReserveJours) }));
            Cliquer(r.Terres[1].Nom); Assert.That(gardees, Is.EqualTo(new[] { r.Terres[1].CellId })); Assert.That(Bulle(r.Terres[1].Nom), Does.Contain(r.Terres[1].Seigneur ?? "sans seigneur"));
        }
        // Un vassal de la liste mène à sa page ; là, on lui cède, on règle ses devoirs, on lui accorde un privilège, et l'armée se mène d'ailleurs.
        [Test] public void Un_vassal_se_regarde_puis_se_regle()
        {
            var etat = PartieFigee.Etat(); Page(etat, PagesDuPays.TERRES, 1); var liste = PartieFigee.Page(PageServie.VASSAUX).Donnees; var moudon = liste.Rangee(PartieFigee.MOUDON); Assert.That(moudon.Ton, Is.EqualTo(TonServi.Mauvais), "échantillon : Moudon est révolté"); Cliquer(moudon.Nom); Assert.That(voisins, Is.EqualTo(new[] { PartieFigee.MOUDON })); Assert.That(ordres, Is.Empty);
            Fermer(); Ouvrir(); var page = PartieFigee.Page(PageServie.VASSAL, PartieFigee.MOUDON).Donnees; var volet = PageNommee(etat, PagesDuPays.UN_VASSAL + " / " + PagesDuPays.UN_VASSAL); Assert.That(volet.Cadre.Find("En-tête/Titre").GetComponent<Text>().text, Is.EqualTo(page.Titre));
            Cliquer(page.Sections[0].Gestes[0].Nom); Parti("apaiser_un_vassal", ("vassal", PartieFigee.MOUDON)); Cliquer(page.Rangee("menages").Nom); Parti("regler_un_vassal", ("vassal", PartieFigee.MOUDON), ("niveau", "menages")); Cliquer(page.Rangee("privilege:haute_justice").Nom); Parti("accorder_un_privilege", ("privilege", "haute_justice"), ("accorde", true));
            Cliquer(page.Sections[0].Gestes[1].Nom); Assert.That(pagesOuvertes, Is.EqualTo(new[] { PagesDuPays.ARMEES })); Assert.That(ordres, Is.Empty);
        }

        // Une loi ou un privilège se confirme avant de partir ; ce qu'un ordre refuse, ce qui attend une autre loi ou d'autres points dit pourquoi, et une loi donnée ne se clique plus.
        [Test] public void Une_loi_et_un_privilege_se_confirment()
        {
            Demande demandee = null; main.Demander = d => demandee = d; var lois = PartieFigee.Page(PageServie.LOIS).Donnees; PageNommee(PartieFigee.Etat(), PagesDuPays.PAYS + " / " + PagesDuPays.LOIS); var offertes = lois.Sections.SelectMany(s => s.Rangees).Where(r => r.Agir != null && r.Agir.Refus == null).ToList(); Assert.That(offertes.Count, Is.EqualTo(2), "échantillon : deux lois se donnent aujourd'hui");
            foreach (var r in offertes) { Cliquer(r.Nom); Assert.That(ordres, Is.Empty, "une loi part sans se confirmer"); Assert.That(demandee.Titre, Is.EqualTo(r.Nom)); demandee.Gestes[0].Agir(); Parti("donner_une_loi", ("loi", r.Cle)); }
            foreach (string cle in new[] { "chatelains", "feux", "montres" }) Eteinte(lois.Rangee(cle).Nom, lois.Rangee(cle).Agir.Refus); Assert.That(lois.Rangee("comptes").Choisie && lois.Rangee("comptes").Agir == null, Is.True, "échantillon : une loi est donnée"); Assert.That(JugesDeLEcran.Commande(toile, lois.Rangee("comptes").Nom).interactable, Is.False);
            Fermer(); Ouvrir(); main.Demander = d => demandee = d; var brute = PartieFigee.Document("partie-savoie"); foreach (var s in Liste(brute["page_ordres"], "sections")) foreach (var r in Liste(s, "rangees")) if (Objet(r)["agir"] != null) Objet(r, "agir")["refus"] = null; main.Page = (nom, sujet) => PartieFigee.PageDe(brute, nom, sujet);
            PageNommee(PartieFigee.Etat(), PagesDuPays.PAYS + " / " + PagesDuPays.ORDRES); var ordre = PartieFigee.PageDe(brute, PageServie.ORDRES, null).Donnees; foreach (var (cle, accorde) in new[] { ("franchises", true), ("juge_des_clercs", false) }) { Cliquer(ordre.Rangee("privilege:" + cle).Nom); Assert.That(ordres, Is.Empty); demandee.Gestes[0].Agir(); Parti("accorder_a_un_ordre", ("privilege", cle), ("accorde", accorde)); }
            // Deux ordres peuvent être du même avis : la noblesse est celui du haut.
            toile.GetComponentsInChildren<Button>(false).First(b => b.name == ordre.Rangee("loyaute:noblesse").Nom).onClick.Invoke(); Assert.That(pagesOuvertes, Is.EqualTo(new[] { PagesDuPays.TERRES + " / " + PagesDuPays.VASSAUX }), "la noblesse mène aux vassaux");
        }

        // Une charge se donne d'un clic, confirmé ; celle qu'on vient de donner se reprend plus tard, et la page dit quand. De la famille on passe à chacun des siens, qu'on confie d'un clic à un maître ;
        // celle qui a déjà un prétendant n'en a pas d'autre, et chaque parti le dit.
        [Test] public void Une_charge_se_donne_et_une_des_siennes_se_confie()
        {
            Demande demandee = null; main.Demander = d => demandee = d; var conseil = PartieFigee.Page(PageServie.CONSEIL).Donnees; PageNommee(PartieFigee.Etat(), PagesDuPays.PAYS + " / " + PagesDuPays.CONSEIL); var tenant = conseil.Sections[0].Rangees.Single(); Assert.That(tenant.Choisie, Is.True, "échantillon : le trésorier est nommé"); Eteinte(tenant.Gestes[0].Nom, tenant.Gestes[0].Refus);
            var offert = conseil.Sections[2].Rangees.First(r => r.Agir?.Refus == null && conseil.Sections[1].Rangees.All(x => x.Nom != r.Nom)); Cliquer(offert.Nom); Assert.That(ordres, Is.Empty, "une charge part sans se confirmer"); demandee.Gestes[0].Agir(); Parti("nommer_au_conseil", ("place", "marechal"), ("personne", offert.Cle.Split(':')[1])); Cliquer(tenant.Nom); Assert.That(voisins, Is.EqualTo(new[] { tenant.Vers.Sujet }));
            Fermer(); Ouvrir(); main.Demander = d => demandee = d; PageNommee(PartieFigee.Etat(), PagesDuPays.PAYS + " / " + PagesDuPays.FAMILLE); Cliquer(PartieFigee.Page(PageServie.FAMILLE).Donnees.Rangee(PartieFigee.BONNE).Nom); Assert.That(voisins, Is.EqualTo(new[] { PartieFigee.BONNE })); Assert.That(ordres, Is.Empty);
            Fermer(); Ouvrir(); main.Demander = d => demandee = d; var bonne = PartieFigee.Page(PageServie.PERSONNE, PartieFigee.BONNE).Donnees; var volet = PageNommee(PartieFigee.Etat(), PagesDuPays.QUELQU_UN + " / " + PagesDuPays.QUELQU_UN); string Titre() => volet.Cadre.Find("En-tête/Titre").GetComponent<Text>().text; Assert.That(Titre(), Is.EqualTo("Bonne de Savoie"));
            var maitre = bonne.Sections.SelectMany(s => s.Rangees).First(r => r.Cle.StartsWith("tuteur:", StringComparison.Ordinal)); Cliquer(maitre.Nom); Parti("confier_l_education", ("personne", PartieFigee.BONNE), ("tuteur", maitre.Cle.Split(':')[1]));
            var parti = bonne.Sections.Last().Rangees.First(); Assert.That(parti.Agir.Refus, Is.Not.Null, "échantillon : Milan a demandé sa main"); Eteinte(parti.Nom, parti.Agir.Refus);
            // Pas encore lue, elle ne montre pas l'identifiant qu'on lui demande.
            Fermer(); Ouvrir(); main.Page = (nom, sujet) => null; volet = PageNommee(PartieFigee.Etat(), PagesDuPays.QUELQU_UN + " / " + PagesDuPays.QUELQU_UN); Assert.That(Titre(), Is.EqualTo(PagesDuPays.QUELQU_UN));
        }

        // La levée : au plus ce que les lieux peuvent donner, répartie entre eux ; les vivres se comptent en jours et partent en kilos.
        [Test] public void Lever_l_ost_repartit_les_hommes_et_compte_leurs_vivres()
        {
            var etat = PartieFigee.Etat(); var volet = Page(etat, PagesDuPays.ARMEES); var l = etat.Ordres.Levee; long plus = IntentionsDeGuerre.Maximum(l); Assert.That(plus, Is.GreaterThan(300)); Assert.That(Curseur("Hommes").maxValue, Is.EqualTo(plus)); Assert.That(Ligne("Ost à Chambéry")[1], Is.EqualTo(TexteDuMonde.Nombre(etat.Ordres.Armees[0].Hommes)));
            Curseur("Hommes").value = 300; volet.Afficher(); Curseur("Vivres").value = 30; volet.Afficher(); Assert.That(ordres, Is.Empty); Cliquer("Lever l'ost"); var o = Parti("lever_armee", ("vivres_kg", Math.Ceiling(30 * 300 * l.RationKgParHommeParJour))); Assert.That(Liste(o, "lieux").Sum(x => (double)((List<object>)x)[2]), Is.EqualTo(300));
            Curseur("Hommes").value = 0; volet.Recrire(); volet.Afficher(); Curseur("Hommes").value = 0; volet.Afficher(); Eteinte("Lever l'ost", "Choisissez combien d'hommes");
        }
        // Sans caserne, la levée est refusée : la page offre de la bâtir, et ne montre pas de glissière qui ne servirait à rien.
        [Test] public void Sans_caserne_la_page_offre_de_la_batir()
        {
            var etat = PartieFigee.Etat(d => { var l = Objet(d["ordres"], "levee"); l["refus"] = "aucune caserne achevée dans la capitale"; Objet(l["batiment"])["refus"] = null; }); Page(etat, PagesDuPays.ARMEES); Assert.That(toile.GetComponentsInChildren<Slider>(false), Is.Empty); Assert.That(JugesDeLEcran.Montre(toile, "Aucune caserne achevée dans la capitale."), Is.True);
            Cliquer("Bâtir la caserne"); Parti("batir_dans_une_province", ("nature", "caserne"));
        }

        [Test] public void La_diplomatie_mene_a_la_paix_et_a_ce_qui_attend_une_reponse()
        {
            var etat = PartieFigee.Etat(); string adverse = null; main.Paix = m => adverse = m; Page(etat, PagesDuPays.DIPLOMATIE); Cliquer("Proposer la paix"); Assert.That(adverse, Is.EqualTo(etat.Guerres.Single().Adversaire(SAVOIE)));
            void Suivre(string dit) => DefautsDeLEcran.Textes(toile).First(t => t.text == dit).transform.parent.GetComponent<Button>().onClick.Invoke(); Suivre("paix proposée"); Suivre("appel aux armes"); Assert.That(decidees, Is.EqualTo(new[] { "offre:0", "demande:0" })); Assert.That(decidees.All(d => etat.Decisions.De(d) != null), Is.True);
            Suivre("allié"); Assert.That(voisins, Is.EqualTo(new[] { "grande-27" })); Assert.That(ordres, Is.Empty);
        }
        // À la page des armées, seules les guerres du pays se montrent, et un allié ne propose pas la paix à la place de celui qui mène.
        [Test] public void Les_guerres_du_pays_se_lisent_a_ses_armees()
        {
            var etat = PartieFigee.Etat(); string adverse = null; main.Paix = m => adverse = m; Page(etat, PagesDuPays.ARMEES); var guerre = etat.Guerres.Single(); Assert.That(etat.Affaires.Guerres.Count, Is.GreaterThan(1), "les guerres des autres ne sont pas les siennes"); string france = etat.NomDe(FRANCE);
            foreach (var g in etat.Affaires.Guerres.Where(g => g.Tete(SAVOIE) == null)) Assert.That(JugesDeLEcran.Montre(toile, etat.NomDe(g.Agresseur)), Is.False, "la guerre de " + etat.NomDe(g.Agresseur) + " se montre");
            Cliquer("Proposer la paix"); Assert.That(adverse, Is.EqualTo(FRANCE)); Cliquer(france); Assert.That(voisins, Is.EqualTo(new[] { FRANCE })); Assert.That(Bulle(france), Does.Contain("Déclarée par : France").And.Contain(MotsDuPays.Phrase(guerre.Texte)));
            // Le même pays, entré dans la guerre d'un autre : l'infobulle dit qui il aide, et la paix n'est plus à lui.
            Fermer(); Ouvrir(); etat = PartieFigee.Etat(d => { var g = Liste(d["guerres"], "guerres").Select(x => Objet(x)).Single(x => (string)x["defenseur"] == SAVOIE); g["defenseur"] = "grande-27"; Liste(g, "allies").Add(new Dictionary<string, object> { ["maison"] = SAVOIE, ["tete"] = "grande-27", ["depuis"] = g["debut"] }); });
            Page(etat, PagesDuPays.ARMEES); Assert.That(Offerte(france), Is.True); Assert.That(Bulle(france), Does.Contain("Vous aidez : Bourgogne")); Assert.That(Offerte("Proposer la paix"), Is.False, "un allié propose la paix"); Assert.That(PagesDuPays.Lien(etat, FRANCE).dit, Is.EqualTo("guerre")); Assert.That(PagesDuPays.Lien(etat, "grande-27").dit, Is.EqualTo("allié de guerre"));
        }
        // Une réponse que l'écran ne sait pas lire se dit à la page qui l'attend, avec sa raison, au lieu d'une attente sans fin ; bien lue ensuite, la page s'écrit.
        [Test] public void Une_lecture_refusee_se_dit_a_sa_page()
        {
            var etat = PartieFigee.Etat(d => Objet(d["registre"]).Remove("vassaux")); var volet = Page(etat, PagesDuPays.TERRES); string raison = etat.Manque<RegistreLu>(); Assert.That(raison, Does.Contain("vassaux")); Assert.That(etat.Manques, Is.EqualTo(new[] { raison }));
            void Dit(string quoi) => Assert.That(JugesDeLEcran.Montre(toile, quoi), Is.True, string.Join(" | ", DefautsDeLEcran.Textes(toile).Select(t => t.text))); Dit(TexteDuMonde.Absence(raison)); Assert.That(JugesDeLEcran.Montre(toile, MotsDuPays.EN_LECTURE), Is.False); Assert.That(etat.Registre, Is.Null);
            etat.Lire(PartieFigee.Lire(PartieFigee.Lecture())); volet.Recrire(); volet.Afficher(); Assert.That(etat.Manques, Is.Empty); Dit(etat.Registre.Terres[0].Nom);
            // Une page que le monde écrit : pas encore lue, refusée, puis servie.
            Fermer(); Ouvrir(); main.Page = (nom, sujet) => null; volet = Page(etat, PagesDuPays.DIPLOMATIE); Dit(MotsDuPays.EN_LECTURE); main.Page = (nom, sujet) => Lecture<PageServie>.Absent(raison); volet.Recrire(); volet.Afficher(); Dit(TexteDuMonde.Absence(raison)); main.Page = PartieFigee.Page; volet.Recrire(); volet.Afficher(); Dit("paix proposée");
        }
        // Le trésor, le commerce, les dettes, les vassaux, la famille, le conseil, la diplomatie et la page d'un voisin s'écrivent telles que le monde les sert : chaque rangée à son rang, avec ses mots.
        [TestCase("Économie / Trésor", PageServie.TRESOR, null)] [TestCase("Économie / Commerce", PageServie.COMMERCE, null)] [TestCase("Économie / Dettes", PageServie.DETTES, null)] [TestCase("Diplomatie / Vos affaires", PageServie.AFFAIRES, null)] [TestCase("Diplomatie / Les pays", PageServie.PAYS_DU_MONDE, null)] [TestCase("Diplomatie / Vos intrigues", PageServie.INTRIGUE, null)] [TestCase("Intriguer / Intriguer", PageServie.INTRIGUER, PartieFigee.MILAN)] [TestCase("Un pays / Un pays", PageServie.PAYS, PartieFigee.MILAN)] [TestCase("Pays / Famille", PageServie.FAMILLE, null)] [TestCase("Pays / Conseil", PageServie.CONSEIL, null)] [TestCase("Quelqu'un / Quelqu'un", PageServie.PERSONNE, PartieFigee.BONNE)] [TestCase("Pays / Ordres", PageServie.ORDRES, null)] [TestCase("Pays / Lois", PageServie.LOIS, null)] [TestCase("Terres / Vos vassaux", PageServie.VASSAUX, null)] [TestCase("Un vassal / Un vassal", PageServie.VASSAL, PartieFigee.MOUDON)]
        public void Une_page_que_le_monde_ecrit_se_lit_telle_quelle(string nom, string servie, string sujet)
        {
            var volet = PageNommee(PartieFigee.Etat(), nom); var p = PartieFigee.Page(servie, sujet).Donnees; var attendues = p.Sections.Where(s => s.Forme != FormeServie.Mesure).SelectMany(s => s.Rangees).ToList(); Assert.That(attendues.Count, Is.GreaterThan(3), "échantillon vide");
            string[] Mots(Transform rangee) => DefautsDeLEcran.Textes(rangee).Where(t => t.transform.parent == rangee).OrderBy(t => t.rectTransform.anchoredPosition.x).Select(t => t.text).ToArray(); var ecrites = volet.Cadre.GetComponentsInChildren<Button>(false).Where(b => b.name != "Fermer" && DefautsDeLEcran.Textes(b.transform).Any(t => t.name == "Texte" && t.transform.parent == b.transform)).OrderByDescending(b => ((RectTransform)b.transform).anchoredPosition.y).ToList();
            Assert.That(ecrites.Select(b => b.name), Is.EqualTo(attendues.Select(r => r.Nom))); for (int i = 0; i < attendues.Count; i++) { Assert.That(Mots(ecrites[i].transform).Skip(1), Is.EqualTo(attendues[i].Cases.Where(c => !string.IsNullOrEmpty(c.Texte)).Select(c => c.Texte)), attendues[i].Cle); Assert.That(ecrites[i].interactable, Is.EqualTo(attendues[i].Vers != null || attendues[i].Agir != null && attendues[i].Agir.Refus == null), attendues[i].Cle); }
            foreach (var s in p.Sections.Where(s => s.Titre != null)) Assert.That(JugesDeLEcran.Montre(volet.Cadre, s.Titre), Is.True, s.Titre); foreach (var g in p.Sections.SelectMany(s => s.Gestes)) { if (g.Refus == null) Assert.That(Offerte(g.Nom), Is.True, g.Nom); else Eteinte(g.Nom, g.Refus); }
        }
        // Le train de vie et l'impôt se règlent d'un clic ; ce qui vaut porte une coche, et ce que le monde refuserait ne se clique pas.
        [Test] public void Un_reglage_du_tresor_part_tel_que_le_monde_l_a_ecrit()
        {
            Page(PartieFigee.Etat(), PagesDuPays.ECONOMIE); var reglages = PartieFigee.Page(PageServie.TRESOR).Donnees.Sections.Where(s => s.Forme == FormeServie.Reglage).ToList(); Assert.That(reglages.Count, Is.GreaterThan(1)); int partis = 0;
            foreach (var s in reglages) { Assert.That(s.Rangees.Count(r => r.Choisie), Is.EqualTo(1), s.Titre); foreach (var r in s.Rangees.Where(r => r.Agir != null && r.Agir.Refus == null)) { Cliquer(r.Nom); PartieFigee.Attendre(() => { main.Depot.Pas(); return !main.Depot.EnVol; }); Assert.That(ordres, Is.EqualTo(new[] { r.Agir.Intention }), r.Cle); ordres.Clear(); partis++; } } Assert.That(partis, Is.GreaterThan(3));
            Assert.That(toile.GetComponentsInChildren<RawImage>(false).Count(i => i.name == "Icône" && i.texture == SocleInterface.Planche("AlertesEtOrdres/coche")), Is.EqualTo(reglages.Count), "une coche par réglage");
        }
        // Les gestes d'un voisin : le cadeau part au clic, la guerre se confirme, et l'alliance qu'il refuserait dit pourquoi.
        [Test] public void Un_geste_envers_un_voisin_part_ou_se_confirme()
        {
            Demande demandee = null; main.Demander = d => demandee = d; var servie = PartieFigee.Page(PageServie.PAYS, PartieFigee.MILAN).Donnees; var gestes = servie.Sections.SelectMany(s => s.Gestes).ToList(); var cadeau = gestes.Single(g => g.Intention != null && g.Intention.Contains("cadeau")); var guerre = gestes.Single(g => g.Engage); var alliance = gestes.Single(g => g.Intention != null && g.Intention.Contains("proposer_alliance")); Assert.That((cadeau.Refus, guerre.Refus), Is.EqualTo(((string)null, (string)null)), "échantillon : ces deux gestes se laissent faire"); Assert.That(alliance.Refus, Is.Not.Null, "échantillon : Milan s'allierait");
            PageNommee(PartieFigee.Etat(), "Un pays / Un pays"); Eteinte(alliance.Nom, alliance.Refus); Cliquer(cadeau.Nom); Parti("envoyer_un_cadeau", ("cible", PartieFigee.MILAN)); Cliquer(guerre.Nom); Assert.That(ordres, Is.Empty, "une guerre part sans se confirmer"); Assert.That(demandee.Titre, Is.EqualTo(guerre.Bulle.Titre)); demandee.Gestes[0].Agir(); Parti("declarer_guerre", ("cible", PartieFigee.MILAN));
        }
        // Le volet d'un voisin porte ses armes et son nom, et le suit quand le joueur en regarde un autre.
        [Test] public void La_page_d_un_voisin_porte_ses_armes()
        {
            var etat = PartieFigee.Etat(); var pages = new PagesDuPays(etat, main); var volet = Montrer(pages.Regarder(PageServie.PAYS, PartieFigee.MILAN)); var tete = volet.Cadre.Find("En-tête"); Assert.That(tete.Find("Titre").GetComponent<Text>().text, Is.EqualTo(PartieFigee.Page(PageServie.PAYS, PartieFigee.MILAN).Donnees.Titre));
            Assert.That(tete.GetComponentsInChildren<RawImage>().Any(i => i.texture == Blasons.De(etat.Armes.De("puissance-14").Ecu)), Is.True, "les armes de Milan"); volet.Montrer(pages.Regarder(PageServie.PAYS, FRANCE), true); Assert.That(tete.Find("Titre").GetComponent<Text>().text, Is.EqualTo("France"), "une page pas encore lue porte déjà le nom du pays");
        }
        // Un hommage prêté par un traité ne se lit que sur la carte ; une maison qui règne sur plusieurs pays n'est la vassale de personne parce qu'un de ses fiefs relève d'un autre.
        [Test] public void Le_suzerain_est_celui_du_pays_ou_la_maison_siege()
        {
            var d = PartieFigee.Document("terres-graine0-europe"); var pays = Liste(d, "pays").Select(p => Objet(p)).ToList(); Dictionary<string, object> Du(string maison, string nom) => pays.Single(p => p["maison"] != null && (string)Objet(p["maison"])["id"] == maison && (string)p["nom"] == nom);
            var etat = PartieFigee.Etat(x => Liste(x["guerres"], "guerres").Clear()); TerresDeLaCarte Relire() { var l = ClientGuerre.RelireTerres(PartieFigee.Ecrire(d)); Assert.That(l.Presente, Is.True, l.Absence); return l.Donnees; } void Poser() { Fermer(); Ouvrir(); etat.Lire(PartieFigee.Lire(PartieFigee.Lecture(x => Liste(x["guerres"], "guerres").Clear())), Relire(), PartieFigee.Armees()); Page(etat, PagesDuPays.PAYS); }
            var savoie = Du(SAVOIE, etat.Nom); string france = (string)Du(FRANCE, "France")["id"]; Assert.That(savoie["suzerain"], Is.Null); Poser(); Assert.That(etat.Suzerain, Is.Null); Assert.That(Ligne("Suzerain").Last(), Is.EqualTo("aucun")); Cliquer("Suzerain"); Assert.That(pagesOuvertes, Is.EqualTo(new[] { PagesDuPays.DIPLOMATIE }));
            savoie["suzerain"] = france; Poser(); Assert.That(etat.Suzerain, Is.EqualTo((FRANCE, "France"))); Assert.That(Ligne("Suzerain").Last(), Is.EqualTo("France")); Assert.That(PagesDuPays.Lien(etat, FRANCE).dit, Is.EqualTo("votre suzerain")); Cliquer("Suzerain"); Assert.That(voisins, Is.EqualTo(new[] { FRANCE }), "le suzerain ne mène pas à sa page");
            savoie["suzerain"] = null; var fief = pays.First(p => p["maison"] == null || (string)Objet(p["maison"])["id"] != SAVOIE && (string)Objet(p["maison"])["id"] != FRANCE); fief["maison"] = savoie["maison"]; fief["suzerain"] = france; Poser(); Assert.That(etat.Suzerain, Is.Null, "un fief qui relève de la France ne donne pas de suzerain à la Savoie");
        }
        // Chaque pays de la liste mène à sa page.
        [Test] public void Un_pays_de_la_liste_mene_a_sa_page()
        {
            Page(PartieFigee.Etat(), PagesDuPays.DIPLOMATIE, 1); var rangees = PartieFigee.Page(PageServie.PAYS_DU_MONDE).Donnees.Sections.SelectMany(s => s.Rangees).ToList(); Assert.That(rangees.Count, Is.GreaterThan(30)); foreach (var r in rangees.Take(5)) Cliquer(r.Nom); Assert.That(voisins, Is.EqualTo(rangees.Take(5).Select(r => r.Vers.Sujet)));
        }

        [Test] public void Les_chantiers_et_la_chronique_sont_ceux_du_monde()
        {
            var etat = PartieFigee.Etat(); Page(etat, PagesDuPays.CHANTIERS); var chantiers = etat.Registre.Chantiers; Assert.That(chantiers.Any(c => c.Arret == null) && chantiers.Any(c => c.Arret != null), Is.True, "un chantier qui avance et un arrêté attendus"); foreach (var c in chantiers) { Assert.That(Ligne(c.Nom).Last(), Is.EqualTo(c.Arret == null ? TexteDuMonde.Jours(c.Jours) : "arrêté")); if (c.Arret != null) Assert.That(Bulle(c.Nom), Does.Contain(c.Arret)); }
            Fermer(); Ouvrir(); Page(etat, PagesDuPays.CHRONIQUE); var siennes = etat.Alertes.Nouvelles.Where(n => n.ChezVous).ToList(); Assert.That(siennes, Is.Not.Empty); foreach (var n in siennes) { Assert.That(Ligne(n.Cle).Last(), Is.EqualTo(MotsDuPays.Date(n.Date))); Assert.That(Bulle(n.Cle), Does.Contain(n.Dit)); }
            var situee = siennes.First(n => n.CellId != null); Cliquer(situee.Cle); Assert.That(vues, Is.EqualTo(new[] { situee.CellId.Value }));
        }

        // --- Le bandeau ----------------------------------------------------------------------------------------------------------------------------

        // Une maison qui a perdu sa dernière terre n'est plus de celles qu'on peut prendre : son pays garde ses armes, sur le bandeau comme sur la carte.
        [Test] public void Une_maison_sans_terre_garde_les_armes_de_son_pays()
        {
            var avant = PartieFigee.Carte(); string savoie = avant.PaysDe(CHAMBERY), france = avant.PaysDe(PARIS); Assert.That(avant.Terres.Count(t => t.Maitre == SAVOIE), Is.GreaterThan(0), "échantillon vide : elle n'avait aucune terre");
            var apres = new TerresDeLaCarte(avant.Tick, avant.Date, avant.Pays, avant.Terres.Select(t => t.Maitre == SAVOIE ? new TerreLue(t.CellId, FRANCE, france, FRANCE) : t)); var partie = PartieFigee.Lire(PartieFigee.Lecture()); var fiches = partie.Jouables.Donnees;
            typeof(LecturePartie).GetProperty("Jouables").GetSetMethod(true).Invoke(partie, new object[] { Lecture<JouablesLus>.De(new JouablesLus(fiches.Tick, fiches.Date, fiches.Fiches.Where(f => f.Id != SAVOIE))) }); Assert.That(partie.Jouable, Is.Null, "échantillon faussé : sa fiche est encore servie");
            var etat = new EtatDuPays { LireLeNom = PartieFigee.NomDuLieu }; etat.Lire(partie, apres, PartieFigee.Armees()); Assert.That((etat.Nom, etat.Couronne), Is.EqualTo(("Savoie", savoie))); Assert.That(CarteDeLaGuerre.PaysDeLaMaison(apres, SAVOIE), Is.EqualTo(savoie));
            var b = new BandeauDuMonde(toile, etat, main); b.Afficher(Color.blue); Assert.That(b.Ecu.texture, Is.SameAs(Blasons.De(etat.Armes, savoie, Color.blue))); Assert.That(etat.Armes.De(savoie), Is.Not.Null, "échantillon vide : ce pays n'a pas d'armes");
            // Une maison que la carte ne connaît pas ne reçoit pas les armes d'une autre.
            Assert.That(CarteDeLaGuerre.PaysDeLaMaison(apres, "maison-inconnue"), Is.EqualTo("maison-inconnue"));
        }

        [Test] public void Le_bandeau_ecrit_le_pays_et_chaque_valeur_mene_a_sa_page()
        {
            var etat = PartieFigee.Etat(); var b = new BandeauDuMonde(toile, etat, main); b.Afficher(Color.blue); JugesDeLEcran.Juger(toile, IDENTIFIANTS); Assert.That(b.NomEcrit, Is.EqualTo(etat.Nom)); Assert.That(etat.Couronne, Is.EqualTo("puissance-20")); Assert.That(b.Ecu.texture, Is.SameAs(Blasons.De(etat.Armes.De(etat.Couronne).Ecu)), "le bandeau ne porte pas les armes du pays");
            Assert.That(b.Valeur("Grain"), Is.EqualTo(MotsDuPays.Masse(etat.Grenier.Value))); Assert.That(b.Valeur("Hommes"), Is.EqualTo(TexteDuMonde.Nombre(etat.Ordres.Levee.Lieux.Sum(l => l.HommesMax)))); Assert.That(b.Valeur("Habitants"), Is.EqualTo(TexteDuMonde.Nombre(etat.Terres.Habitants)));
            foreach (string cle in MotsDuPays.JAUGES) Assert.That(b.Valeur(etat.Pays.Jauges[cle].Nom), Is.EqualTo(MotsDuPays.Entier(etat.Pays.Jauges[cle].Valeur))); foreach (string cle in MotsDuPays.POINTS) { var p = etat.Pays.Points[cle]; Assert.That(b.Valeur(p.Nom), Is.EqualTo(MotsDuPays.Entier(p.Valeur))); Assert.That(b.Tendance(p.Nom), Is.EqualTo(MotsDuPays.Signe(p.ParMois.Value))); }
            Assert.That(b.Tendance("Grain"), Does.StartWith("+")); foreach (string cellule in BandeauDuMonde.CELLULES) { Assert.That(Bulle(cellule), Is.Not.Empty); Cliquer(cellule); } Assert.That(pagesOuvertes, Is.EqualTo(new[] { PagesDuPays.ECONOMIE + " / " + PagesDuPays.TRESOR, PagesDuPays.ECONOMIE + " / " + PagesDuPays.RESERVES, PagesDuPays.ARMEES, PagesDuPays.TERRES }.Concat(Enumerable.Repeat(PagesDuPays.PAYS, 6))));
            // Le trésor est la rangée que le monde écrit pour le bandeau : son nombre, ce qu'un mois y change, et ce que dit son infobulle.
            var florins = PartieFigee.Page(PageServie.BANDEAU).Donnees.Rangee("florins"); Assert.That((b.Valeur("Trésor"), b.Tendance("Trésor")), Is.EqualTo((florins.Cases[0].Texte, florins.Cases[1].Texte))); Assert.That(florins.Bulle.Lignes, Is.Not.Empty); foreach (var l in florins.Bulle.Lignes) Assert.That(Bulle("Trésor"), Does.Contain(l.Libelle)); Assert.That(DefautsDeLEcran.Textes(b.Cadre).Single(t => t.text == florins.Cases[1].Texte).color, Is.EqualTo(Pieces.Couleur(DessinServi.De(florins.Cases[1].Ton))));
        }
        // Une lecture refusée s'écrit « — », jamais zéro ; un monde muet le dit et ne laisse aucun nombre d'avant.
        [Test] public void Le_bandeau_ne_remplace_pas_une_absence_par_zero()
        {
            var etat = PartieFigee.Etat(d => { d["ordres"] = new Dictionary<string, object>(); Objet(d["pays"], "jauges", "points").Remove("plume"); }); var b = new BandeauDuMonde(toile, etat, main); b.Afficher(null); Assert.That(b.Valeur("Hommes"), Is.EqualTo(MotsDuPays.ABSENTE)); Assert.That(b.Valeur("Grain"), Is.Not.EqualTo(MotsDuPays.ABSENTE)); Assert.That(b.Valeur("Trésor"), Is.Not.EqualTo(MotsDuPays.ABSENTE));
            foreach (var muette in new Func<string, string, Lecture<PageServie>>[] { (nom, sujet) => null, (nom, sujet) => Lecture<PageServie>.Absent("muet") }) { main.Page = muette; etat.Recrire(); b.Afficher(null); Assert.That((b.Valeur("Trésor"), b.Tendance("Trésor")), Is.EqualTo((MotsDuPays.ABSENTE, ""))); }
            etat.Lire(Muette()); b.Afficher(Color.blue); Assert.That(b.Ecu.texture, Is.SameAs(Blasons.Uni(Color.blue)), "sans pays connu, l'écu est uni, à la couleur que la carte donne"); Assert.That(b.NomEcrit, Is.EqualTo(BandeauDuMonde.PANNE)); Assert.That(DefautsDeLEcran.Textes(toile).Select(t => t.text), Is.EqualTo(new[] { BandeauDuMonde.PANNE }), "un nombre d'avant reste à l'écran");
        }

        // Une nouvelle trop longue pour une ligne en prend deux, ou trois : elle se lit entière, sa date aussi.
        [Test] public void Une_nouvelle_ne_se_coupe_pas()
        {
            const string COURTE = "La famine prend Chambéry", LONGUE = "Fièvre à Chambéry · Puits neuf, rue de la Croix-d'Or · 1 863 malades, 143 morts"; var feuille = new Feuille(SocleInterface.Cadre(toile, "Page", 0, 0, 400, 0), 400); feuille.Commencer(); feuille.Nouvelle("courte", "AlertesEtOrdres/famine", COURTE, "2 mars", new Bulle("Famine", COURTE + "."), null); float une = feuille.Hauteur;
            feuille.Nouvelle("longue", "AlertesEtOrdres/fievre", LONGUE, "30 septembre", new Bulle("Fièvre", LONGUE + "."), null); Assert.That(feuille.Hauteur - une, Is.GreaterThan(une), "la nouvelle longue ne prend pas plus de place"); feuille.Finir(); var ecrits = DefautsDeLEcran.Textes(toile).Select(t => t.text).ToArray(); Assert.That(ecrits, Does.Contain(COURTE).And.Contain(LONGUE).And.Contain("30 septembre")); Assert.That(DefautsDeLEcran.Debordent(toile), Is.Empty);
            const string NOCES = "Abd al-Rahman ibn Mozni épouse Tazwara, fille du seigneur de la campagne de Matmata, à 127 km au sud"; float deux = feuille.Hauteur - une; feuille.Commencer(); feuille.Nouvelle("noces", "Famille/lignee", NOCES, "30 septembre", new Bulle("Mariage", NOCES + "."), null); feuille.Finir(); Assert.That(feuille.Hauteur, Is.GreaterThan(deux), "la nouvelle de trois lignes n'en a que deux"); Assert.That(DefautsDeLEcran.Debordent(toile), Is.Empty);
            // Ce que la page a mesuré avant ne change pas la largeur d'un bouton : son libellé se lit entier.
            feuille.Commencer(); feuille.Nouvelle("courte", "AlertesEtOrdres/famine", COURTE, "2 mars", new Bulle("Famine", COURTE + "."), null); feuille.Gestes(new Geste("Lever", "AlertesEtOrdres/camp", () => { }, "Une armée.").Avec("Lever 12 262 hommes")); feuille.Finir(); Assert.That(DefautsDeLEcran.Textes(toile).Select(t => t.text), Does.Contain("Lever 12 262 hommes")); Assert.That(DefautsDeLEcran.LibellesCoupes(toile), Is.Empty);
            // La même rangée reprise pour une nouvelle courte revient à une ligne.
            feuille.Commencer(); feuille.Nouvelle("courte", "AlertesEtOrdres/famine", COURTE, "2 mars", new Bulle("Famine", COURTE + "."), null); feuille.Nouvelle("autre", "AlertesEtOrdres/famine", COURTE, "2 mars", new Bulle("Famine", COURTE + "."), null); Assert.That(feuille.Hauteur, Is.EqualTo(2 * une)); feuille.Finir(); Assert.That(DefautsDeLEcran.Debordent(toile), Is.Empty);
        }

        // --- Le temps ------------------------------------------------------------------------------------------------------------------------------

        (BlocDuTemps bloc, List<double> reglees, ReglageDuTemps temps, int[] bascules) Horloge(EtatDuPays etat) { var reglees = new List<double>(); var bascules = new int[1]; var temps = new ReglageDuTemps { Date = () => etat.Date, JoursParSeconde = () => 0, Regler = reglees.Add, Basculer = () => bascules[0]++ }; return (new BlocDuTemps(toile, etat, temps), reglees, temps, bascules); }

        [Test] public void Le_temps_dit_le_jour_la_saison_et_le_ciel_servis()
        {
            var etat = PartieFigee.Etat(); var (bloc, _, _, _) = Horloge(etat); bloc.Afficher(); JugesDeLEcran.Juger(toile, IDENTIFIANTS); var t = etat.Temps; Assert.That(bloc.DateEcrite, Is.EqualTo(TexteDuMonde.Date(etat.Date.Value))); Assert.That(Bulle("Saison"), Does.StartWith(t.NomDeLaSaison)); Assert.That(Bulle("Temps qu'il fait"), Does.StartWith(t.NomDuCiel));
            Assert.That(DefautsDeLEcran.Textes(toile).Single(x => x.name == "Température").text, Is.EqualTo(t.TemperatureC.ToString("0").Replace('-', '−') + " °C")); Assert.That(bloc.Cadre.Find("Saison").GetComponent<RawImage>().texture, Is.SameAs(SocleInterface.Planche("Temps/" + t.Saison))); Assert.That(bloc.Cadre.Find("Temps qu'il fait").GetComponent<RawImage>().texture, Is.SameAs(SocleInterface.Planche("Temps/" + t.Ciel)));
        }
        // Chaque jour de l'année s'écrit sans toucher le signe du ciel.
        [Test] public void Toute_date_tient_a_sa_place()
        {
            var etat = PartieFigee.Etat(); var jour = etat.Date.Value; var temps = new ReglageDuTemps { Date = () => jour, JoursParSeconde = () => 0, Regler = _ => { }, Basculer = () => { } }; var bloc = new BlocDuTemps(toile, etat, temps); var date = bloc.Cadre.Find(BlocDuTemps.DATE).GetComponent<Text>(); float large = 0;
            for (int j = 1; j <= 365; j++) { jour = new DateDuMonde(1400, j); bloc.Afficher(); Assert.That(date.text, Is.EqualTo(TexteDuMonde.Date(jour))); large = Mathf.Max(large, date.preferredWidth); Assert.That(date.preferredWidth, Is.LessThanOrEqualTo(date.rectTransform.rect.width), "« " + date.text + " » déborde"); }
            var ciel = (RectTransform)bloc.Cadre.Find("Temps qu'il fait"); Assert.That(date.rectTransform.anchoredPosition.x + large, Is.LessThan(ciel.anchoredPosition.x), "une date touche le signe du ciel");
        }
        // La frise : douze mois à la longueur que le monde leur donne, à la teinte de leur saison, le passé jusqu'au jour courant.
        [Test] public void La_frise_place_les_mois_et_le_jour()
        {
            var etat = PartieFigee.Etat(); var (bloc, _, _, _) = Horloge(etat); bloc.Afficher(); var frise = (RectTransform)bloc.Cadre.Find(BlocDuTemps.FRISE); float jour = frise.sizeDelta.x / 365, fin = 0;
            for (int m = 0; m < 12; m++) { var c = (RectTransform)frise.Find("Mois " + (m + 1)); var lu = etat.Temps.Mois[m]; Assert.That(c.anchoredPosition.x, Is.EqualTo(fin).Within(.5f), "mois " + (m + 1)); Assert.That(c.sizeDelta.x + 1, Is.EqualTo((lu.Dernier - lu.Premier + 1) * jour).Within(.5f)); Assert.That(c.GetComponent<Image>().color, Is.EqualTo(SocleInterface.Couleur(lu.Saison))); fin = lu.Dernier * jour; Assert.That(Bulle(c.name), Does.Contain("Récolte")); }
            Assert.That(fin, Is.EqualTo(frise.sizeDelta.x).Within(.5f)); Assert.That(((RectTransform)frise.Find("Passé")).sizeDelta.x, Is.EqualTo((etat.Date.Value.JourDeLAnnee - 1) * jour).Within(.5f));
        }
        [Test] public void Le_temps_se_regle_et_dit_pourquoi_il_ne_se_regle_pas()
        {
            var etat = PartieFigee.Etat(); var (bloc, reglees, temps, bascules) = Horloge(etat); bloc.Afficher(); Assert.That(bloc.Pause.Geste.Engage, Is.True, "en pause, le bouton se voit"); Cliquer(BlocDuTemps.PAUSE); Assert.That(bascules[0], Is.EqualTo(1)); for (int i = 1; i <= 5; i++) Cliquer("Vitesse " + i); Assert.That(reglees, Is.EqualTo(HorlogeDeCarte.PALIERS.Skip(1)));
            temps.JoursParSeconde = () => HorlogeDeCarte.PALIERS[3]; bloc.Afficher(); Assert.That(bloc.Pause.Geste.Engage, Is.False); var or = SocleInterface.Couleur("or-clair"); Assert.That(Enumerable.Range(1, 5).Select(i => bloc.Cadre.Find("Vitesse " + i + "/Pointe").GetComponent<Image>().color == or), Is.EqualTo(new[] { true, true, true, false, false }));
            temps.Refus = () => REFUS; bloc.Afficher(); Assert.That(bloc.Pause.Clic.interactable, Is.False); Assert.That(Bulle(BlocDuTemps.PAUSE), Does.Contain(REFUS)); reglees.Clear(); JugesDeLEcran.Commande(toile, "Vitesse 5").onClick.Invoke(); Assert.That(reglees, Is.Empty, "le temps se règle malgré le refus"); Assert.That(Bulle("Vitesse 5"), Does.Contain(REFUS));
        }
        // Les échéances sont à leur jour ; deux trop proches se rangent côte à côte ; celle de l'an prochain ne se montre pas.
        [Test] public void Les_echeances_se_posent_a_leur_jour()
        {
            var etat = PartieFigee.Etat(); var (bloc, _, _, _) = Horloge(etat); bloc.Afficher(); int menees = 0; Echeance Dans(long jours, string dit) => new Echeance { Icone = "AlertesEtOrdres/chantier", Dit = dit, Jours = jours, Clic = () => menees++ };
            bloc.Marquer(new[] { Dans(101, "La grange"), Dans(100, "Le moulin"), Dans(400, "L'an prochain") }); var frise = bloc.Cadre.Find(BlocDuTemps.FRISE); var reperes = frise.GetComponentsInChildren<Button>(false).Where(b => b.name == "Échéance").Select(b => (RectTransform)b.transform).OrderBy(r => r.anchoredPosition.x).ToList(); Assert.That(reperes.Count, Is.EqualTo(2));
            float la = (etat.Date.Value.JourDeLAnnee - 1 + 100) * ((RectTransform)frise).sizeDelta.x / 365; Assert.That(reperes[0].anchoredPosition.x + reperes[0].sizeDelta.x / 2, Is.EqualTo(la).Within(.5f)); Assert.That(DefautsDeLEcran.Recouvrements(reperes.ToArray()), Is.Empty); Assert.That(reperes.Select(r => r.GetComponent<Infobulle>().Phrase), Is.EqualTo(new[] { "Le moulin\nDans 100 jours.", "La grange\nDans 101 jours." })); reperes[1].GetComponent<Button>().onClick.Invoke(); Assert.That(menees, Is.EqualTo(1));
        }

        // --- Les alertes ---------------------------------------------------------------------------------------------------------------------------

        static Dictionary<string, object> Alertes(string quand) => Objet(PartieFigee.Document("alertes-savoie"), quand);
        Transform[] Fanions(RangeeDAlertes r) => r.Cadre.Cast<Transform>().Where(t => t.gameObject.activeSelf).OrderBy(t => ((RectTransform)t).anchoredPosition.x).ToArray();

        // Toutes les sortes à la fois : chacune a sa place, dans l'ordre de gravité du monde, son icône, sa matière, et le compte de ses cas. Rien ne s'annonce à l'ouverture.
        [Test] public void Les_alertes_se_rangent_de_la_plus_grave_a_la_moins_grave()
        {
            var etat = PartieFigee.Etat(null, Alertes("tout")); var r = new RangeeDAlertes(toile, etat, main, null); r.Afficher(0); Assert.That(DefautsDeLEcran.Debordent(toile).Concat(DefautsDeLEcran.Fuites(toile, IDENTIFIANTS)), Is.Empty); var servies = etat.Alertes.Alertes.Take(RangeeDAlertes.AU_PLUS).ToList(); Assert.That(servies.Count, Is.GreaterThan(14)); Assert.That(r.AnnonceEcrite, Is.Null, "une partie qui s'ouvre n'annonce rien");
            var fanions = Fanions(r); Assert.That(fanions.Select(f => f.name), Is.EqualTo(servies.Select(a => a.Nom))); Assert.That(servies.Select(a => (int)a.Gravite), Is.Ordered, "du danger à la bonne nouvelle"); for (int i = 0; i < fanions.Length; i++) { var a = servies[i]; Assert.That(fanions[i].GetComponent<Image>().sprite, Is.SameAs(MatieresCabinet.De(MotsDuPays.Fanion(a.Gravite)))); Assert.That(fanions[i].GetComponentsInChildren<Text>(false).Select(t => t.text), Is.EqualTo(a.Nombre > 1 ? new[] { TexteDuMonde.Nombre(a.Nombre) } : new string[0]), a.Nom); foreach (var c in a.Cas) Assert.That(Bulle(a.Nom), Does.Contain(a.Nombre == 1 ? c.Dit : c.Lieu)); }
            Assert.That(DefautsDeLEcran.Recouvrements(fanions.Select(f => (RectTransform)f).ToArray()), Is.Empty); Assert.That(servies.Where(a => a.Sorte != "defaite" && MotsDuPays.IconeDAlerte(a.Sorte) == "AlertesEtOrdres/alerte").Select(a => a.Sorte), Is.Empty, "des alertes n'ont que l'icône de repli");
        }
        // Le clic gauche mène au premier cas, puis au suivant ; le droit range l'alerte, et seul un cas neuf la rappelle, en l'annonçant.
        [Test] public void Une_alerte_mene_a_ses_cas_et_se_range()
        {
            Dictionary<string, object> Deux(params int[] cas) { var d = Alertes("calme"); var modele = Objet(Liste(Alertes("tout"), "alertes").First(a => (string)Objet(a)["sorte"] == "famine")); modele["cas"] = cas.Select(i => { var c = new Dictionary<string, object>(Objet(Liste(Alertes("tout"), "alertes").Where(a => (string)Objet(a)["sorte"] == "famine").SelectMany(a => Liste(a, "cas")).First())) { ["cle"] = "famine:" + i, ["cell_id"] = (double)i }; return (object)c; }).ToList(); modele["nombre"] = (double)cas.Length; Liste(d, "alertes").Add(modele); return d; }
            void Lire(EtatDuPays e, Dictionary<string, object> alertes) => e.Lire(PartieFigee.Lire(PartieFigee.Lecture(null, alertes))); var suivies = new List<string>(); var etat = PartieFigee.Etat(null, Deux(CHAMBERY_, BOURG)); var r = new RangeeDAlertes(toile, etat, main, (a, c) => suivies.Add(c.Cle)); r.Afficher(0);
            for (int i = 0; i < 3; i++) Clic(Fanions(r)[0], PointerEventData.InputButton.Left); Assert.That(vues, Is.EqualTo(new long[] { CHAMBERY_, BOURG, CHAMBERY_ })); Assert.That(suivies, Is.EqualTo(new[] { "famine:" + CHAMBERY_, "famine:" + BOURG, "famine:" + CHAMBERY_ }));
            Clic(Fanions(r)[0], PointerEventData.InputButton.Right); Assert.That(Fanions(r), Is.Empty); Lire(etat, Deux(CHAMBERY_)); r.Afficher(1); Assert.That(Fanions(r), Is.Empty, "un cas connu rappelle l'alerte rangée"); Assert.That(r.AnnonceEcrite, Is.Null);
            Lire(etat, Deux(CHAMBERY_, 10444)); r.Afficher(2); Assert.That(Fanions(r).Length, Is.EqualTo(1), "un cas neuf ne rappelle pas l'alerte"); Assert.That(r.AnnonceEcrite, Is.EqualTo("Famine")); r.Afficher(2 + RangeeDAlertes.DUREE_S - .1); Assert.That(r.AnnonceEcrite, Is.Not.Null); r.Afficher(2 + RangeeDAlertes.DUREE_S + .1); Assert.That(r.AnnonceEcrite, Is.Null);
            Lire(etat, Alertes("calme")); r.Afficher(20); Assert.That(Fanions(r), Is.Empty, "une cause finie laisse son fanion");
        }
        const int CHAMBERY_ = (int)CHAMBERY, BOURG = 10434;

        // Le reçu d'un ordre se dit sous les alertes, avec la raison d'un refus.
        [Test] public void Le_recu_d_un_ordre_s_annonce()
        {
            var r = new RangeeDAlertes(toile, PartieFigee.Etat(null, Alertes("calme")), main, null); r.Afficher(0); void Envoyer(string nom) { main.Ordonner("{}", nom); PartieFigee.Attendre(() => { main.Depot.Pas(); return !main.Depot.EnVol; }); }
            Envoyer("Moulin à Chambéry"); r.Afficher(1); Assert.That(r.AnnonceEcrite, Is.EqualTo("Moulin à Chambéry : ordre donné.")); recu = RecuIntention.Refusee(409, REFUS); Envoyer("Marché"); r.Afficher(2); Assert.That(r.AnnonceEcrite, Is.EqualTo("Marché : " + MotsDuPays.Phrase(REFUS)), "le reçu neuf attend l'ancien");
            recu = RecuIntention.Absente("coupé"); Envoyer("Grange"); r.Afficher(3); Assert.That(r.AnnonceEcrite, Is.EqualTo("Grange : le monde n'a pas reçu l'ordre."));
        }
        // Un ordre à la fois : le même clic répété n'en envoie pas deux.
        [Test] public void Un_ordre_en_vol_retient_les_suivants()
        {
            var attente = new System.Threading.ManualResetEventSlim(false); int partis = 0; var depot = new Depot(json => { System.Threading.Interlocked.Increment(ref partis); attente.Wait(5000); return recu; }, () => SAVOIE); int suites = 0, relus = 0; depot.Accepte = () => relus++;
            Assert.That(depot.Envoyer("{}", "Un", () => suites++), Is.True); Assert.That(depot.Envoyer("{}", "Deux", () => suites++), Is.False); attente.Set(); PartieFigee.Attendre(() => { depot.Pas(); return !depot.EnVol; }); Assert.That((partis, suites, relus), Is.EqualTo((1, 1, 1))); Assert.That(depot.Dit, Does.StartWith("Un"));
        }

        // --- Les affaires en cours -----------------------------------------------------------------------------------------------------------------

        static void SansAffaires(Dictionary<string, object> d) { Liste(d["ordres"], "armees").Clear(); Liste(d["guerres"], "guerres").Clear(); Liste(d["guerres"], "sieges").Clear(); Liste(d["registre"], "chantiers").Clear(); }
        [Test] public void Les_affaires_en_cours_menent_a_ce_qu_elles_nomment()
        {
            var etat = PartieFigee.Etat(); long? choisie = null; main.Armee = a => choisie = a; var liste = new ListeDesAffaires(toile, etat, main); liste.Afficher(); JugesDeLEcran.Juger(toile, IDENTIFIANTS); Assert.That(Ligne("Armées").Last(), Is.EqualTo("1")); Cliquer("Ost à Chambéry"); Assert.That(choisie, Is.EqualTo(etat.Ordres.Armees[0].Identifiant));
            float Voile() => JugesDeLEcran.Commande(toile, "Ost à Chambéry").colors.normalColor.a; float eteinte = Voile(); liste.Afficher(choisie); Assert.That(Voile(), Is.GreaterThan(eteinte + .1f), "la ligne de l'armée tenue ne s'allume pas"); var c = etat.Registre.Chantiers[0]; Cliquer(c.Nom); Assert.That(gardees, Is.EqualTo(new[] { c.CellId }));
            Assert.That(c.Nom, Does.Contain(" : ")); Assert.That(Ligne(c.Nom)[0], Is.EqualTo("Château des comtes")); Assert.That(Bulle(c.Nom), Does.Contain(c.Nom)); Assert.That(DefautsDeLEcran.Coupes(liste.Cadre), Is.Empty);
        }
        [Test] public void Sans_affaire_la_liste_ne_se_montre_pas_et_trop_d_affaires_renvoient_a_leur_page()
        {
            var liste = new ListeDesAffaires(toile, PartieFigee.Etat(SansAffaires), main); liste.Afficher(); Assert.That(liste.Cadre.gameObject.activeSelf, Is.False);
            var etat = PartieFigee.Etat(d => { SansAffaires(d); for (int i = 0; i < 9; i++) Liste(d["registre"], "chantiers").Add(new Dictionary<string, object> { ["arret"] = null, ["cell_id"] = (double)CHAMBERY, ["cle"] = "10433:" + i, ["jours"] = 10d + i, ["lieu"] = "Chambéry", ["lot"] = null, ["nom"] = "Chantier " + i, ["ouvrage"] = "grange", ["part"] = .5 }); }); liste = new ListeDesAffaires(toile, etat, main); liste.Afficher(); Assert.That(liste.Cadre.gameObject.activeSelf, Is.True); Assert.That(liste.Cadre.GetComponentsInChildren<Button>(false).Count(b => b.name.StartsWith("Chantier ")), Is.EqualTo(6)); Assert.That(JugesDeLEcran.Montre(toile, "et 3 autres"), Is.True); Cliquer("Chantiers : la suite"); Assert.That(pagesOuvertes, Is.EqualTo(new[] { PagesDuPays.CHANTIERS }));
        }

        // --- L'armée tenue -------------------------------------------------------------------------------------------------------------------------

        FicheDArmee Tenir(EtatDuPays etat, Func<string, long, Lecture<OrdresDeGuerre>> lire = null) { var f = new FicheDArmee(toile, etat, main, lire ?? ((m, c) => PartieFigee.Ordres())); f.Choisir(etat.Ordres.Armees[0].Identifiant); f.Afficher(); return f; }
        // L'armée figée, telle que le monde la dirait un autre jour ; et le devis de sa marche, changé de même.
        static EtatDuPays AvecLArmee(Action<Dictionary<string, object>> changer) => PartieFigee.Etat(d => changer(Objet(Liste(d["ordres"], "armees")[0])));
        static Func<string, long, Lecture<OrdresDeGuerre>> DevisDe(Action<Dictionary<string, object>> changer) => (m, c) => { var d = Objet(PartieFigee.Document("partie-savoie"), "ordres"); changer(Objet(Liste(d, "armees")[0], "marche")); return ClientGuerre.RelireOrdres(PartieFigee.Ecrire(d), SAVOIE); };
        // Les images d'un jeu : la fiche et le dépôt passent, l'un après l'autre, assez pour que tout ce qui peut partir soit parti.
        void Images(FicheDArmee f, int n = 6) { for (int i = 0; i < n; i++) { f.Afficher(); main.Depot.Pas(); System.Threading.Thread.Sleep(2); } }

        // Une terre désignée suffit : le monde dit la route, et l'ordre part. Il se lit à la fiche, sans clignoter, avant même que le monde l'ait redit.
        [Test] public void Une_terre_designee_donne_l_ordre_de_marche()
        {
            var etat = PartieFigee.Etat(); var a = etat.Ordres.Armees[0]; var f = Tenir(etat, DevisDe(m => m["jours"] = 4d)); JugesDeLEcran.Juger(toile, IDENTIFIANTS); Assert.That(Ligne("Ordres"), Is.EqualTo(new[] { TexteDuMonde.Nombre(a.Hommes), MotsDuPays.Duree(a.VivresKg / (a.Hommes * etat.Ordres.Levee.RationKgParHommeParJour)) }));
            Cliquer(FicheDArmee.MARCHER); f.Afficher(); Assert.That(f.EnVisee, Is.True); JugesDeLEcran.Juger(toile, IDENTIFIANTS); Cliquer(FicheDArmee.MARCHER); f.Afficher(); Assert.That(f.EnVisee, Is.False, "le même bouton ne lâche pas la visée");
            f.Viser(PARIS); PartieFigee.Attendre(() => { f.Afficher(); return main.Depot.Envoye != null; }); string[] dite = { "Vers Paris", TexteDuMonde.Jours(4) }; Assert.That(Ligne(FicheDArmee.ROUTE), Is.EqualTo(dite)); Parti("marcher", ("armee", a.Identifiant), ("cell", PARIS));
            // Le monde n'a pas encore redit l'ordre : la fiche le tient déjà pour donné. Redit, la terre désignée lui laisse la place, et la ligne ne change pas.
            string[] donnee = { "Vers Paris", dite[1] + " · " + FicheDArmee.DEMAIN }; Images(f); Assert.That(Ligne(FicheDArmee.ROUTE), Is.EqualTo(donnee)); JugesDeLEcran.Juger(toile, IDENTIFIANTS); Assert.That(f.Visee, Is.EqualTo(PARIS));
            etat.Lire(PartieFigee.Lire(PartieFigee.Lecture(d => Objet(Liste(d["ordres"], "armees")[0])["ordre"] = new Dictionary<string, object> { ["type"] = "marcher", ["destination"] = new List<object> { (double)PARIS, 0d } }))); Images(f); Assert.That((f.Visee, f.Vers), Is.EqualTo(((long?)null, (long?)PARIS))); Assert.That(Ligne(FicheDArmee.ROUTE), Is.EqualTo(donnee)); Assert.That(ordres, Is.Empty, "l'ordre part deux fois");
            // Tant que le jour n'est pas passé, une autre terre donne un autre ordre ; il remplace le premier.
            f.Viser(10434); PartieFigee.Attendre(() => { f.Afficher(); main.Depot.Pas(); return ordres.Count > 0; }); Parti("marcher", ("armee", a.Identifiant), ("cell", 10434L));
        }
        // Une route plus longue que les vivres ne part pas d'un clic : elle attend l'accord du joueur, ou qu'il y renonce.
        [Test] public void Une_marche_sans_assez_de_vivres_attend_l_accord()
        {
            var etat = PartieFigee.Etat(); var a = etat.Ordres.Armees[0]; var f = Tenir(etat); f.Viser(PARIS); Assert.That(f.Confirmer(), Is.False, "la marche part avant que le monde ait dit la route"); PartieFigee.Attendre(() => { f.Afficher(); return f.Marche != null; });
            double jours = a.VivresKg / (a.Hommes * etat.Ordres.Levee.RationKgParHommeParJour); Assert.That(jours, Is.LessThan(f.Marche.Jours), "échantillon faussé : les vivres suffisent"); Images(f); Assert.That(ordres, Is.Empty, "la marche part sans assez de vivres"); JugesDeLEcran.Juger(toile, IDENTIFIANTS);
            Assert.That(Ligne(FicheDArmee.ROUTE), Is.EqualTo(new[] { "Vers Paris", TexteDuMonde.Jours(f.Marche.Jours) + ", vivres pour " + MotsDuPays.Duree(jours) })); Cliquer(FicheDArmee.RENONCER); f.Afficher(); Assert.That((f.Visee, f.Vers), Is.EqualTo(((long?)null, (long?)null))); Assert.That(Offerte(FicheDArmee.CONFIRMER), Is.False);
            f.Viser(PARIS); PartieFigee.Attendre(() => { f.Afficher(); return f.Marche != null; }); Cliquer(FicheDArmee.CONFIRMER); Parti("marcher", ("armee", a.Identifiant), ("cell", PARIS)); Images(f); Assert.That(Offerte(FicheDArmee.CONFIRMER), Is.False, "l'ordre donné se confirme encore"); Assert.That(ordres, Is.Empty, "l'ordre part deux fois");
        }
        [Test] public void Une_marche_refusee_dit_sa_raison_et_ne_part_pas()
        {
            var f = Tenir(PartieFigee.Etat(), DevisDe(m => { m["refus"] = "la mer coupe la route"; m["jours"] = 4d; })); f.Viser(PARIS); PartieFigee.Attendre(() => { f.Afficher(); return f.Marche != null; }); Images(f); Assert.That(Ligne(FicheDArmee.ROUTE), Is.EqualTo(new[] { "Vers Paris", MotsDuPays.Phrase("la mer coupe la route") }));
            Assert.That(Offerte(FicheDArmee.CONFIRMER), Is.False); Assert.That(f.Confirmer(), Is.False); Assert.That(ordres, Is.Empty); Eteinte(FicheDArmee.ASSIEGER, "cette place est à vous");
        }
        // Un ordre déjà donné, une armée déjà en marche ou au siège : la fiche dit où elle va, ce qui lui reste, et tient le bouton de ce qu'elle fait.
        [Test] public void La_fiche_dit_ou_va_l_armee()
        {
            Dictionary<string, object> Donne(string type) => new Dictionary<string, object> { ["type"] = type, ["destination"] = null };
            // `tenu` : le seul bouton allumé ; `dit` : la ligne de route, vide quand elle ne s'écrit pas.
            void Juger(EtatDuPays etat, string tenu, params string[] dit)
            {
                var f = Tenir(etat); Images(f, 2); Assert.That(Ligne(FicheDArmee.ROUTE), Is.EqualTo(dit)); JugesDeLEcran.Juger(toile, IDENTIFIANTS);
                foreach (string nom in new[] { FicheDArmee.MARCHER, FicheDArmee.ASSIEGER, FicheDArmee.RENVOYER }) Assert.That(JugesDeLEcran.Commande(toile, nom).image.sprite == MatieresCabinet.De(Plaque.Choisi), Is.EqualTo(nom == tenu), nom + " : allumé, ou non, à tort");
                Object.DestroyImmediate(f.Cadre.gameObject);
            }
            Juger(PartieFigee.Etat(), null); Juger(AvecLArmee(a => a["ordre"] = Donne("assieger")), FicheDArmee.ASSIEGER, "Siège de Chambéry", "commence demain"); Juger(AvecLArmee(a => a["ordre"] = Donne("renvoyer_armee")), FicheDArmee.RENVOYER, "Renvoi", "demain");
            Juger(AvecLArmee(a => { a["destination"] = new List<object> { (double)PARIS, 0d }; a["arrivee"] = new Dictionary<string, object> { ["km"] = 344.2, ["jours"] = 18d }; }), FicheDArmee.MARCHER, "Vers Paris", "encore 18 jours");
            // Au siège de Bourg-en-Bresse, ouvert au jour 48 du monde figé.
            var assiege = AvecLArmee(a => a["siege"] = 10434d); Juger(assiege, FicheDArmee.ASSIEGER, "Siège de Bourg-en-Bresse", "depuis " + TexteDuMonde.Jours(assiege.Tick - 48));
        }
        // La route se lit avant de donner l'ordre : la souris posée sur une terre, l'armée tenue en dit la longueur, et si ses vivres y suffisent.
        [Test] public void La_marche_se_lit_sous_la_souris_avant_l_ordre()
        {
            int lues = 0; Lecture<OrdresDeGuerre> Compter(string m, long c) { System.Threading.Interlocked.Increment(ref lues); return PartieFigee.Ordres(); } var f = Tenir(PartieFigee.Etat(), Compter); Bulle Dite() { var b = new Bulle("terre"); f.Completer(b, PARIS); return b; }
            f.Apercevoir(PARIS, 0); f.Apercevoir(PARIS, FicheDArmee.POSE_S / 2); Assert.That((lues, f.LectureEnVol, Dite().Lignes.Count), Is.EqualTo((0, false, 0)), "la souris qui passe demande une route"); double t = FicheDArmee.POSE_S; PartieFigee.Attendre(() => { f.Apercevoir(PARIS, t += .01); return Dite().Lignes.Count > 0; });
            var marche = PartieFigee.Ordres().Donnees.Armees[0].Marche; Assert.That(Dite().Lignes.Select(l => (l.libelle, l.valeur, l.ton)).ToArray(), Is.EqualTo(new[] { ("Marche", TexteDuMonde.Jours(marche.Jours), Ton.Mauvais), ("Vivres pour", MotsDuPays.Duree(18), Ton.Mauvais) }));
            for (int i = 0; i < 5; i++) f.Apercevoir(PARIS, t += 1); Assert.That(lues, Is.EqualTo(1), "la même terre se redemande"); f.Apercevoir(10434, t); Assert.That(Dite().Lignes, Is.Empty, "la route d'une terre se dit d'une autre"); f.Choisir(null); f.Apercevoir(PARIS, t += 1); f.Apercevoir(PARIS, t += 1); Assert.That((lues, Dite().Lignes.Count), Is.EqualTo((1, 0)), "sans armée tenue, une route se demande"); Assert.That(ordres, Is.Empty);
        }
        // Une armée de la carte se nomme à son survol : à qui elle est, ce qu'elle fait, ses hommes, et ce qui la lie au joueur. La sienne ne dit pas qu'elle est la sienne.
        [Test] public void Une_armee_se_nomme_sous_la_souris()
        {
            var etat = PartieFigee.Etat(); var armees = PartieFigee.Armees().Armees; string Dite(string maison, bool siege) { var a = armees.First(x => x.Maison == maison && x.Siege != null == siege); var b = PagesDuPays.DeLArmee(etat, a); Assert.That(b.EnTexte, Does.Contain(TexteDuMonde.Nombre(a.Hommes))); foreach (string id in IDENTIFIANTS) Assert.That(b.EnTexte, Does.Not.Contain(id)); return b.EnTexte; }
            Assert.That(Dite(FRANCE, true), Does.StartWith("Armée de France\nAssiège Bourg-en-Bresse.").And.Contain("guerre")); Assert.That(Dite(FRANCE, false), Does.Contain("En marche vers Chambéry.")); Assert.That(Dite(SAVOIE, false), Does.Contain("Au camp, Chambéry.").And.Not.Contain("Avec vous"));
        }
        // Le chef prend la tête d'une armée ou la quitte, du même bouton : il s'allume quand il la mène, et le monde dit avant le clic ce qu'il y apporte et ce qu'il y risque.
        [Test] public void Le_chef_prend_la_tete_de_son_armee_et_la_quitte()
        {
            var etat = PartieFigee.Etat(); var a = etat.Ordres.Armees[0]; var f = Tenir(etat); bool Allume(string nom) => JugesDeLEcran.Commande(toile, nom).image.sprite == MatieresCabinet.De(Plaque.Choisi); Assert.That((a.Tete.Meneur, Allume(FicheDArmee.MENER), Offerte(FicheDArmee.RENTRER)), Is.EqualTo(((string)null, false, false)));
            foreach (var l in a.Tete.Mener.Lignes) Assert.That(Bulle(FicheDArmee.MENER), Does.Contain(l.Libelle), l.Libelle); Assert.That(Bulle(FicheDArmee.MENER), Does.Contain("Lui succéderait")); JugesDeLEcran.Juger(toile, IDENTIFIANTS); Cliquer(FicheDArmee.MENER); Parti("mener_l_armee", ("armee", a.Identifiant), ("mene", true)); Object.DestroyImmediate(f.Cadre.gameObject);
            // Il est à sa tête : le bouton allumé l'en retire, et la page des armées le dit.
            var menee = AvecLArmee(x => { x["meneur"] = new Dictionary<string, object> { ["nom"] = "Amédée VIII de Savoie", ["personne"] = "personne-grande-12" }; Objet(x, "mener")["refus"] = "Amédée VIII de Savoie mène déjà cette armée"; Objet(x, "rentrer")["refus"] = null; });
            f = Tenir(menee); Assert.That(Allume(FicheDArmee.RENTRER), Is.True); Assert.That(Offerte(FicheDArmee.MENER), Is.False); JugesDeLEcran.Juger(toile, IDENTIFIANTS); Cliquer(FicheDArmee.RENTRER); Parti("mener_l_armee", ("armee", a.Identifiant), ("mene", false)); Object.DestroyImmediate(f.Cadre.gameObject);
            Page(menee, PagesDuPays.ARMEES); Assert.That(Bulle("Ost à Chambéry"), Does.Contain("À sa tête").And.Contain("Amédée VIII de Savoie")); JugesDeLEcran.Juger(toile, IDENTIFIANTS);
        }
        // Ce qui l'en empêche se lit au bouton éteint.
        [Test] public void Un_chef_empeche_dit_pourquoi_il_ne_mene_pas()
        {
            Tenir(AvecLArmee(x => Objet(x, "mener")["refus"] = "Amédée VIII de Savoie n'a pas sa majorité")); Eteinte(FicheDArmee.MENER, "Amédée VIII de Savoie n'a pas sa majorité"); JugesDeLEcran.Juger(toile, IDENTIFIANTS);
        }
        // Renvoyer une armée se confirme ; une armée que le monde n'a plus ferme sa fiche.
        [Test] public void Renvoyer_se_confirme_et_une_armee_perdue_ferme_sa_fiche()
        {
            var etat = PartieFigee.Etat(); var f = Tenir(etat); Demande demande = null; main.Demander = d => demande = d; Cliquer(FicheDArmee.RENVOYER); Assert.That(ordres, Is.Empty, "l'armée est renvoyée sans confirmation"); Assert.That(demande.Detail.EnTexte, Does.Contain(TexteDuMonde.Nombre(etat.Ordres.Armees[0].HommesRendus))); demande.Gestes[0].Agir(); Parti("renvoyer_armee", ("armee", etat.Ordres.Armees[0].Identifiant));
            etat.Lire(PartieFigee.Lire(PartieFigee.Lecture(d => Liste(d["ordres"], "armees").Clear()))); f.Afficher(); Assert.That(f.Choisie, Is.Null); Assert.That(f.Cadre.gameObject.activeSelf, Is.False);
        }

        // --- La province ---------------------------------------------------------------------------------------------------------------------------

        PageDeProvince Province(string nom, EtatDuPays etat, Action<Dictionary<string, object>> changer = null)
        {
            var d = Objet(PartieFigee.Document("provinces-savoie"), nom); changer?.Invoke(d); long cellule = (long)(double)d["cell_id"]; var lue = ClientProvince.Relire(PartieFigee.Ecrire(d), cellule); Assert.That(lue.Presente, Is.True, lue.Absence); var lecture = new LectureDeProvince((c, m) => lue); lecture.Choisir(cellule); PartieFigee.Attendre(() => { lecture.Pas(SAVOIE, 0); return lecture.Montree != null; }); return new PageDeProvince(etat, main, lecture, _ => "montagne");
        }
        [TestCase("chambery")] [TestCase("france")] [TestCase("vassal")] [TestCase("sans_maison")] [TestCase("aux_portes")] [TestCase("malade")] [TestCase("fermee")] public void Une_province_tient_dans_ses_lignes(string nom)
        {
            var etat = PartieFigee.Etat(); var page = Province(nom, etat).Page; Assert.That(page.Onglets.Count, Is.EqualTo(1), "la province ne tient plus sur une seule page"); var volet = Montrer(page); JugesDeLEcran.Juger(toile, IDENTIFIANTS); Assert.That(volet.Cadre.GetComponentsInChildren<Button>(false).Length, Is.GreaterThan(2));
        }
        // La page de la capitale se lit d'un regard : à 1920 × 1080 elle tient dans le volet quand rien n'y est signalé, avec quatre alertes à la fois, et quand une liste à bâtir est ouverte.
        [TestCase(0, null)] [TestCase(4, null)] [TestCase(4, PageDeProvince.BATIR)] [TestCase(4, PageDeProvince.SPECIALITE)] public void La_capitale_tient_sans_defiler(int alertes, string depliee)
        {
            var d = Alertes("tout"); var liste = Liste(d, "alertes"); bool Ici(object a) => Liste(Objet(a), "cas").Any(c => (long)(double)Objet(c)["cell_id"] == CHAMBERY); foreach (var trop in liste.Where(Ici).Skip(alertes).ToList()) liste.Remove(trop); Assert.That(liste.Count(Ici), Is.EqualTo(alertes), "échantillon faussé : pas assez d'alertes à Chambéry");
            var volet = Montrer(Province("chambery", PartieFigee.Etat(null, d)).Page); if (depliee != null) Deplier(volet, depliee); Canvas.ForceUpdateCanvases(); var glisse = volet.Cadre.GetComponentInChildren<ScrollRect>(); Assert.That((toile.rect.size - new Vector2(1920, 1080)).magnitude, Is.LessThan(.01f), "la toile jugée n'a pas la taille de l'écran");
            Assert.That(glisse.content.rect.height, Is.GreaterThan(600), "échantillon vide : la page n'écrit presque rien"); Assert.That(glisse.content.rect.height, Is.LessThanOrEqualTo(glisse.viewport.rect.height + .5f)); Assert.That(glisse.vertical, Is.False);
        }
        // Une province partagée montre le pays de son bourg avec ses armes, puis l'écu de chaque autre pays, dont l'infobulle dit les lieux et les habitants ; les lieux de ces pays portent leurs armes.
        [Test] public void Une_province_partagee_montre_ses_pays()
        {
            string Pays() => DefautsDeLEcran.Textes(toile).Single(t => t.name == "Pays").text; RawImage[] Images(string nom) => toile.GetComponentsInChildren<RawImage>(false).Where(i => i.name == nom && i.enabled).ToArray();
            var etat = PartieFigee.Etat(); Texture Armes(string pays) => Blasons.De(etat.Armes.De(pays).Ecu); Montrer(Province("chambery", etat).Page); Assert.That(Pays(), Is.EqualTo("Savoie")); Assert.That(Images("Écu").Single(i => i.transform.parent.name == "Vue de la province").texture, Is.SameAs(Armes("puissance-20")));
            Assert.That(Images("Autre pays").Select(i => i.texture), Is.EqualTo(new[] { Armes("puissance-3") }));
            var lieux = Liste(Objet(PartieFigee.Document("provinces-savoie"), "chambery"), "lieux").Select(l => Objet(l)).Where(l => etat.Carte.NomDuPays(etat.Carte.PaysDuLieu(CHAMBERY, (long)(double)l["rang"])) == "France").ToList(); Assert.That(lieux, Is.Not.Empty); Assert.That(Bulle("Autre pays"), Does.StartWith("France").And.Contain("Ses lieux ici : " + lieux.Count).And.Contain("Leurs habitants : " + TexteDuMonde.Nombre(lieux.Sum(l => (long)(double)l["habitants"]))));
            var portes = Images("Écu").Where(i => i.transform.parent.name != "Vue de la province").ToArray(); Assert.That(portes.Length, Is.EqualTo(lieux.Count), "les lieux d'un autre pays, et eux seuls, portent un écu"); Assert.That(portes.All(i => i.texture == Armes("puissance-3")), Is.True);
            Fermer(); Ouvrir(); Montrer(Province("france", etat).Page); Assert.That(Pays(), Is.EqualTo("France")); Assert.That(Images("Autre pays"), Is.Empty, "Paris n'est qu'à la France");
            // Chaque terre partagée de l'Europe : la ligne tient, et tous ses pays se lisent.
            int partagees = 0; foreach (var t in etat.Carte.Terres) { string dit = DossierTerritoire.Autres(etat.Carte, t.CellId, t.Pays); if (dit == null) continue; partagees++; Assert.That(dit.Length, Is.LessThanOrEqualTo(26), dit); }
            Assert.That(partagees, Is.GreaterThan(50), "échantillon vide");
        }
        // Un lieu survolé ou cliqué dans la page se dit à la carte ; désigné ou choisi sur la carte, il s'allume dans la page, lui seul.
        [Test] public void Un_lieu_se_montre_de_la_page_a_la_carte_et_de_la_carte_a_la_page()
        {
            var etat = PartieFigee.Etat(); var province = Province("chambery", etat); var choisis = new List<(long, long)>(); main.Lieu = (cellule, rang) => choisis.Add((cellule, rang)); Montrer(province.Page); long[] servis = Liste(Objet(PartieFigee.Document("provinces-savoie"), "chambery"), "lieux").Select(l => (long)(double)Objet(l)["rang"]).ToArray();
            var cartes = toile.GetComponentsInChildren<Button>(false).Where(b => b.name.StartsWith("Lieu ", StringComparison.Ordinal)).ToArray(); Assert.That(cartes.Length, Is.EqualTo(servis.Length).And.GreaterThan(3), "une carte par lieu servi");
            void Souris(Button carte, bool dessus) { var e = new PointerEventData(null); if (dessus) ExecuteEvents.Execute(carte.gameObject, e, ExecuteEvents.pointerEnterHandler); else ExecuteEvents.Execute(carte.gameObject, e, ExecuteEvents.pointerExitHandler); }
            float[] Contours() => cartes.Select(c => c.transform.Find("Contour").GetComponent<Image>()).Select(i => i.enabled ? i.color.a : 0f).ToArray(); var vus = new List<long>(); Assert.That(province.Survole, Is.Null); Assert.That(Contours(), Is.All.Zero);
            for (int k = 0; k < cartes.Length; k++)
            {
                Souris(cartes[k], true); Assert.That(province.Survole.HasValue, Is.True, "le lieu survolé ne se dit pas à la carte"); var (cellule, rang) = province.Survole.Value; vus.Add(rang); Assert.That(cellule, Is.EqualTo(CHAMBERY)); cartes[k].onClick.Invoke(); Assert.That(choisis.Last(), Is.EqualTo((CHAMBERY, rang)));
                Souris(cartes[k], false); Assert.That(province.Survole, Is.Null, "la souris partie, le lieu reste désigné"); province.Eclairer((CHAMBERY, rang), null); float leger = Contours()[k]; Assert.That(leger, Is.InRange(.2f, .8f)); Assert.That(Contours().Count(a => a > 0f), Is.EqualTo(1), "un autre lieu s'allume avec lui"); Assert.That(province.LieuAllume, Is.Null);
                province.Eclairer(null, (CHAMBERY, rang)); Assert.That(Contours()[k], Is.EqualTo(1f), "choisi, il ne se distingue pas d'un lieu survolé"); Assert.That(province.LieuAllume, Is.EqualTo((int?)rang)); province.Eclairer((PARIS, rang), (PARIS, rang)); Assert.That(Contours(), Is.All.Zero, "un lieu d'une autre terre s'allume ici");
            }
            Assert.That(vus, Is.EquivalentTo(servis));
        }
        // La faim est d'un seul lieu de la terre : sa ligne le nomme, quand « Réserve » compte tout le grain de la province. Plusieurs cas tiennent en une ligne.
        [Test] public void Une_province_nomme_le_lieu_qui_a_faim()
        {
            void Signaler(params (long rang, string lieu, string mesure)[] cas) => Affamer(null, cas);
            Signaler((0, "Chambéry", "23 jours")); Assert.That(Ligne("Famine au bourg"), Is.EqualTo(new[] { "Famine au bourg", "23 jours" }));
            Signaler((1, "Grenoble", "9 jours")); Assert.That(Ligne("Famine, Grenoble"), Is.EqualTo(new[] { "Famine, Grenoble", "9 jours" }));
            Signaler((8, "campagne de Chambéry, à 79 km au sud-ouest", "9 jours")); Assert.That(Ligne("Famine, à 79 km au sud-ouest"), Is.EqualTo(new[] { "Famine, à 79 km au sud-ouest", "9 jours" }));
            Signaler((0, "Chambéry", "23 jours"), (1, "Grenoble", "9 jours")); Assert.That(Ligne("Famine"), Is.EqualTo(new[] { "Famine", "2 cas" })); Assert.That(Bulle("Famine"), Does.Contain("Chambéry : 23 jours").And.Contain("Grenoble : 9 jours"));
        }
        // La page de Chambéry, où ces lieux ont faim ; `changer` retouche la province servie.
        void Affamer(Action<Dictionary<string, object>> changer, params (long rang, string lieu, string mesure)[] cas)
        {
            Fermer(); Ouvrir(); var d = Alertes("tout"); var faim = Objet(Liste(d, "alertes").First(a => (string)Objet(a)["sorte"] == "famine")); string modele = PartieFigee.Ecrire(Objet(Liste(faim, "cas")[0])); var liste = Liste(faim, "cas"); liste.Clear();
            foreach (var (rang, lieu, mesure) in cas) { var c = LecteurJson.LireObjet(modele); c["cle"] = "famine:" + rang; c["rang"] = (double)rang; c["lieu"] = lieu; c["mesure"] = mesure; liste.Add(c); }
            faim["nombre"] = (double)cas.Length; Montrer(Province("chambery", PartieFigee.Etat(null, d), changer).Page); JugesDeLEcran.Juger(toile, IDENTIFIANTS);
        }
        // Un lieu sans nom ne se dit que par sa place, sur sa carte comme dans une alerte, que le nom de son bourg s'élide ou se contracte après « campagne de ».
        [TestCase("Orléans", "campagne d'Orléans")] [TestCase("Les monts des Ksour", "campagne des monts des Ksour")] [TestCase("Le Souf", "campagne du Souf")] [TestCase("La Mitidja", "campagne de la Mitidja")]
        public void Un_lieu_sans_nom_ne_dit_que_sa_place(string bourg, string campagne)
        {
            string servi = campagne + ", à 79 km au sud-ouest"; Affamer(d => { d["nom"] = bourg; var lieu = Liste(d, "lieux").Select(l => Objet(l)).Single(l => (double)l["rang"] == 8); lieu["nom"] = servi; }, (8, servi, "9 jours"));
            Assert.That(Ligne("Famine, à 79 km au sud-ouest"), Is.EqualTo(new[] { "Famine, à 79 km au sud-ouest", "9 jours" })); var cartes = toile.GetComponentsInChildren<Button>(false).Where(b => b.name.StartsWith("Lieu ", StringComparison.Ordinal)).Select(b => b.name).ToArray();
            Assert.That(cartes, Has.Member("Lieu 79 km sud-ouest")); Assert.That(cartes.Where(c => c.IndexOf("campagne", StringComparison.OrdinalIgnoreCase) >= 0), Is.Empty, "une carte dit « campagne »");
        }
        // Chez soi : la ville, la levée, les bâtiments ; ce qui se bâtit part au clic, ce qui est refusé dit pourquoi.
        [Test] public void Sa_capitale_offre_ses_gestes()
        {
            var etat = PartieFigee.Etat(); int villes = 0; main.Ville = () => villes++; Montrer(Province("chambery", etat, d => { foreach (var b in Liste(d, "batiments")) if ((string)Objet(b)["nature"] == "caserne") Objet(b)["refus"] = null; }).Page);
            Cliquer(PageDeProvince.VILLE); Assert.That(villes, Is.EqualTo(1)); Cliquer(PageDeProvince.LEVER); Assert.That(pagesOuvertes, Is.EqualTo(new[] { PagesDuPays.ARMEES })); Assert.That(Offerte(PageDeProvince.DECLARER) || Offerte(PageDeProvince.PAIX), Is.False);
            Cliquer(PageDeProvince.AMELIORER); Parti("ameliorer_une_province", ("cell", CHAMBERY)); Assert.That(Bulle(PageDeProvince.AMELIORER), Does.Contain("Places à bâtir : +1").And.Match(@"Coûte : \d+ points? de Plume")); Fermer(); Ouvrir(); main.RefusDeLaVille = () => "Aucune ville bâtie ici."; Montrer(Province("chambery", etat).Page); Eteinte(PageDeProvince.VILLE, "Aucune ville bâtie ici.");
        }
        // Les places d'une province : ce qui y est, ce qui s'y bâtit, ce qui ouvre demain, puis les places libres. L'une d'elles ouvre la liste de ce qui peut s'y bâtir : un clic
        // l'ordonne et referme la liste, une ligne éteinte dit ce qui manque.
        [Test] public void Une_place_libre_se_remplit()
        {
            var etat = PartieFigee.Etat(); void Permettre(Dictionary<string, object> d) { foreach (var b in Liste(d, "batiments")) if ((string)Objet(b)["nature"] == "caserne") Objet(b)["refus"] = null; } var volet = Montrer(Province("chambery", etat, Permettre).Page);
            RectTransform Case(string nom) => toile.GetComponentsInChildren<Infobulle>(false).Select(i => (RectTransform)i.transform).Single(c => c.name == nom && c.parent.name == "Places de la province"); bool Signe(string nom, string signe) => Case(nom).Find(signe) is Transform t && t.gameObject.activeSelf && (!t.TryGetComponent<Graphic>(out var g) || g.enabled);
            var servis = Liste(Objet(PartieFigee.Document("provinces-savoie"), "chambery"), "batiments").Select(b => Objet(b)).ToList(); Assert.That(servis.Where(b => (string)b["etat"] != "absent").Select(b => (string)b["nom"] + " " + b["etat"]), Is.EqualTo(new[] { "Moulin chantier", "Marché commande", "Grange bati" }), "échantillon changé");
            Assert.That(Case("Moulin").parent.Cast<Transform>().Where(c => c.gameObject.activeSelf).OrderBy(c => ((RectTransform)c).anchoredPosition.x).Select(c => c.name), Is.EqualTo(new[] { "Moulin", "Marché", "Grange", PageDeProvince.BATIR, PageDeProvince.PLACE_LIBRE, PageDeProvince.PLACE_LIBRE }));
            Assert.That(new[] { "Moulin", "Marché", "Grange" }.Select(n => (Signe(n, "Jauge"), Signe(n, "Sablier"), Signe(n, "Spécialité"))), Is.EqualTo(new[] { (true, false, false), (false, true, false), (false, false, false) })); Assert.That(DefautsDeLEcran.Textes(toile).Select(t => t.text), Has.Member("3 sur 6 places")); Assert.That(Offerte("Caserne") || Offerte("Vignoble"), Is.False);
            Deplier(volet, PageDeProvince.BATIR); JugesDeLEcran.Juger(toile, IDENTIFIANTS); string[] Absents(bool specialite) => servis.Where(b => (string)b["etat"] == "absent" && (b["groupe"] != null) == specialite).Select(b => (string)b["nom"]).ToArray(); Assert.That(Absents(false).Length + Absents(true).Length, Is.EqualTo(servis.Count - 3)); Assert.That(Absents(true).Length, Is.GreaterThan(3)); Assert.That(DefautsDeLEcran.Textes(toile).Select(t => t.text).Where(t => t.EndsWith("…")), Is.Empty, "ce que donne un bâtiment se lit coupé");
            Assert.That(Absents(false).All(Offerte), Is.True); Assert.That(Absents(true).Any(Offerte), Is.False); Assert.That(DefautsDeLEcran.Textes(toile).Select(t => t.text), Has.No.Member("Grain").And.No.Member("Lieux")); Eteinte("Forteresse", MotsDuPays.Raison((string)servis.Single(b => (string)b["nature"] == "forteresse")["refus"], SAVOIE));
            Cliquer("Caserne"); Parti("batir_dans_une_province", ("nature", "caserne"), ("cell", CHAMBERY)); volet.Afficher(); Assert.That(Offerte("Caserne"), Is.False, "l'ordre donné, la liste reste ouverte"); Assert.That(DefautsDeLEcran.Textes(toile).Select(t => t.text), Has.Member("Lieux"));
            Deplier(volet, PageDeProvince.BATIR); Deplier(volet, PageDeProvince.RETOUR); Assert.That(Offerte("Forteresse"), Is.False); Deplier(volet, PageDeProvince.BATIR); Deplier(volet, PageDeProvince.BATIR); Assert.That(Offerte("Forteresse"), Is.False, "la même place ne referme pas sa liste");
        }
        // Une province choisit sa spécialité dans une liste qui dit où elle se vendrait et ce qu'elle rapporterait ; choisie, sa place a un bord d'or et sa ligne dit ce qu'elle vend.
        [Test] public void Une_province_a_une_specialite()
        {
            var etat = PartieFigee.Etat(); var volet = Montrer(Province("chambery", etat, d => { foreach (var b in Liste(d, "batiments")) if ((string)Objet(b)["nature"] == "alpage") Objet(b)["refus"] = null; }).Page); Assert.That(Ligne(PageDeProvince.SPECIALITE), Has.Member("à choisir")); Deplier(volet, PageDeProvince.SPECIALITE); JugesDeLEcran.Juger(toile, IDENTIFIANTS);
            var alpage = Liste(Objet(PartieFigee.Document("provinces-savoie"), "chambery"), "batiments").Select(b => Objet(b)).Single(b => (string)b["nature"] == "alpage"); var vente = Objet(alpage["vente"]); string Florins(object v) => TexteDuMonde.Nombre((long)Math.Round((double)v)) + " fl.";
            Assert.That(Ligne("Alpage"), Is.EqualTo(new[] { "Alpage", (string)vente["marche"], Florins(alpage["florins"]).Replace(" fl.", ""), "+" + Florins(vente["au_tresor"]).Replace(" fl.", "") })); Assert.That(DefautsDeLEcran.Textes(toile).Select(t => t.text), Has.Member("florins, et gain par an")); Assert.That((double)vente["au_tresor"], Is.GreaterThan(1)); Assert.That(Bulle("Alpage"), Does.Contain("Se vendrait à : " + vente["marche"]).And.Contain("Le bourg en vendrait : " + Florins(vente["florins_par_an"]))); Cliquer("Alpage"); Parti("batir_dans_une_province", ("nature", "alpage"), ("cell", CHAMBERY));
            Fermer(); Ouvrir(); Montrer(Province("vassal", etat).Page); var bord = toile.GetComponentsInChildren<Image>(false).Where(i => i.name == "Spécialité" && i.enabled && i.transform.parent.parent.name == "Places de la province").ToArray(); Assert.That(bord.Select(i => i.transform.parent.name), Is.EqualTo(new[] { "Alpage" }));
            Assert.That(Ligne("Alpage"), Has.Some.EndsWith("fl. par an")); Assert.That(Bulle("Alpage"), Does.Contain("Se vend à : ")); Assert.That(Offerte(PageDeProvince.SPECIALITE), Is.False, "la spécialité choisie s'offre encore");
        }
        // La peste aux portes : sa province se ferme d'un clic, puis se rouvre ; sans peste, ou chez un autre, le geste n'est pas là.
        [Test] public void Une_province_se_ferme_contre_la_peste()
        {
            var etat = PartieFigee.Etat(); Montrer(Province("chambery", etat).Page); Assert.That(Offerte(PageDeProvince.FERMER) || Offerte(PageDeProvince.ROUVRIR), Is.False);
            Fermer(); Ouvrir(); Montrer(Province("aux_portes", etat).Page); Assert.That(Bulle(PageDeProvince.FERMER), Does.Contain("Commerce : arrêté")); Cliquer(PageDeProvince.FERMER); Assert.That(Parti("fermer_une_province", ("cell", CHAMBERY))["fermee"], Is.EqualTo(true));
            Fermer(); Ouvrir(); Montrer(Province("aux_portes", etat, d => Objet(d["peste"])["commandee"] = true).Page); Eteinte(PageDeProvince.FERMER, "C'est ordonné pour demain.");
            Fermer(); Ouvrir(); Montrer(Province("fermee", etat).Page); Assert.That(Bulle(PageDeProvince.ROUVRIR), Does.Contain("40 jours")); Cliquer(PageDeProvince.ROUVRIR); Assert.That(Parti("fermer_une_province", ("cell", CHAMBERY))["fermee"], Is.EqualTo(false));
            Fermer(); Ouvrir(); Montrer(Province("malade", etat).Page); Assert.That(Offerte(PageDeProvince.FERMER) || Offerte(PageDeProvince.ROUVRIR), Is.False);
        }
        // Chez l'ennemi, la paix ; chez un autre, la guerre, qui se confirme avant de partir ; chez son vassal, ni l'une ni l'autre.
        [Test] public void Une_terre_d_ailleurs_offre_la_paix_ou_la_guerre()
        {
            string adverse = null; main.Paix = m => adverse = m; Montrer(Province("france", PartieFigee.Etat()).Page); Assert.That(Offerte(PageDeProvince.DECLARER), Is.False); Cliquer(PageDeProvince.PAIX); Assert.That(adverse, Is.EqualTo(FRANCE)); Assert.That(Offerte(PageDeProvince.BATIR) || Offerte(PageDeProvince.SPECIALITE), Is.False, "on ne bâtit pas chez un autre");
            Fermer(); Ouvrir(); Demande demande = null; main.Demander = d => demande = d; Montrer(Province("france", PartieFigee.Etat(d => Liste(d["guerres"], "guerres").Clear())).Page); Assert.That(Offerte(PageDeProvince.PAIX), Is.False); Assert.That(Bulle(PageDeProvince.DECLARER), Does.Contain("Des lieux de la même terre obéissent aux deux pays.")); Cliquer(PageDeProvince.DECLARER); Assert.That(ordres, Is.Empty, "la guerre part sans confirmation"); demande.Gestes[0].Agir(); Parti("declarer_guerre", ("cible", FRANCE));
            Fermer(); Ouvrir(); var volet = Montrer(Province("vassal", PartieFigee.Etat()).Page); Assert.That(Offerte(PageDeProvince.DECLARER) || Offerte(PageDeProvince.PAIX), Is.False); Deplier(volet, PageDeProvince.BATIR); Eteinte("Caserne", Refus("vassal", "caserne"));
        }
        // Une lecture partie pour une autre terre ne se montre pas.
        [Test] public void La_province_montree_est_celle_choisie()
        {
            var attente = new System.Threading.ManualResetEventSlim(false); var lecture = new LectureDeProvince((c, m) => { if (c == PARIS) attente.Wait(5000); return PartieFigee.Province(c == PARIS ? "france" : "chambery"); }); lecture.Choisir(PARIS); lecture.Pas(SAVOIE, 0); lecture.Choisir(CHAMBERY); Assert.That(lecture.Montree, Is.Null); attente.Set();
            PartieFigee.Attendre(() => { lecture.Pas(SAVOIE, 0); Assert.That(lecture.Montree?.CellId, Is.Null.Or.EqualTo(CHAMBERY)); return lecture.Montree != null; });
        }

        // La province choisie se relit sans cesse ; sa page ne se récrit que si le service en dit autre chose.
        [Test] public void La_province_relue_pareille_ne_se_recrit_pas()
        {
            ProvinceLue servie = PartieFigee.Province("chambery").Donnees; int lues = 0; var lecture = new LectureDeProvince((c, m) => { lues++; return Lecture<ProvinceLue>.De(servie); }); lecture.Choisir(CHAMBERY);
            bool Relue(double quand) { bool change = false; int avant = lues; PartieFigee.Attendre(() => { change |= lecture.Pas(SAVOIE, quand); return lues > avant && !lecture.EnVol; }); return change | lecture.Pas(SAVOIE, quand); }
            Assert.That(Relue(0), Is.True, "la province lue ne s'écrit pas"); Assert.That(lecture.Montree, Is.SameAs(servie)); Assert.That(Relue(10), Is.False, "la même province se récrit"); servie = PartieFigee.Province("chambery").Donnees; Assert.That(Relue(20), Is.True, "une province neuve ne se récrit pas"); Assert.That(lecture.Montree, Is.SameAs(servie));
        }

        // --- La paix et la petite fenêtre ----------------------------------------------------------------------------------------------------------

        [Test] public void La_paix_se_compose_puis_se_propose()
        {
            var etat = PartieFigee.Etat(); TermesDePaix demandes = null; int lectures = 0; var paix = new PageDePaix(etat, main, (m, c, t) => { demandes = t; lectures++; return PartieFigee.DevisDePaix(); }); void Lire(double quand) => PartieFigee.Attendre(() => { paix.Pas(quand); return paix.Devis != null && !paix.EnVol; }); paix.Ouvrir(FRANCE); Lire(0);
            var volet = Montrer(paix.Page); for (int i = 0; i < 3; i++) { volet.Choisir(i); JugesDeLEcran.Juger(toile, IDENTIFIANTS); } var sienne = paix.Devis.SesTerres[0].CellId; var mienne = paix.Devis.MesTerres[0].CellId; Assert.That(paix.Basculer(sienne) && paix.Basculer(mienne), Is.True); Assert.That(paix.Basculer(999999), Is.False, "une terre que personne ne peut céder s'ajoute"); Assert.That(paix.Terres, Is.EquivalentTo(new[] { sienne, mienne }));
            int avant = lectures; Lire(0); Assert.That(lectures, Is.GreaterThan(avant), "les termes changés ne se pèsent pas de nouveau"); Assert.That(demandes.Recoit.Terres, Is.EqualTo(new[] { (int)sienne })); paix.Basculer(mienne);
            // Le grain ne va que dans un sens.
            volet.Choisir(2); Curseur("Grain").value = 50000; volet.Choisir(1); volet.Afficher(); Assert.That(paix.Termes.Donne.GrainKg, Is.EqualTo(50000)); Cliquer(PageDePaix.HOMMAGE); volet.Choisir(2); Cliquer(PageDePaix.HOMMAGE); Assert.That((paix.Termes.Recoit.Hommage, paix.Termes.Donne.Hommage), Is.EqualTo((false, true)), "deux pays ne se font pas hommage l'un à l'autre");
            volet.Choisir(0); Assert.That(Ligne("Vous cédez").Last(), Does.Contain("votre hommage"), "l'hommage cédé est celui du joueur"); Assert.That(ordres, Is.Empty); Assert.That(Bulle(PageDePaix.PROPOSER), Does.Contain("refuserait")); Cliquer(PageDePaix.PROPOSER); var o = Parti("proposer_paix", ("cible", FRANCE)); Assert.That(Objet(o["termes"], "donne")["grain_kg"], Is.EqualTo(50000)); Assert.That(Liste(Objet(o["termes"], "recoit"), "terres"), Is.EqualTo(new object[] { (double)sienne }));
        }

        // Les décisions de la partie figée : une guerre qu'on lui déclare, un allié qui l'appelle, la main de sa sœur qu'on lui demande, une paix qu'on lui propose, une famine qui dure, un agent pris, une charte, le pape qui l'excommunie, un empereur à élire, un vassal qui se révolte, un concile, une terre à vendre.
        static readonly string[] DECISIONS = { "guerre:90", "demande:0", "mariage:0", "offre:0", "evenement:famine:60", "intrigue:grande-72:53", "requete:charte:55", "excommunie:58", "election:100", "revolte:" + PartieFigee.MOUDON + ":57", "concile:pise", "demande:1" };
        // Une décision : ses réponses disent ce qu'elles changent ; la touche Entrée n'en choisit aucune ; elle part telle que le monde l'a écrite, ou mène où il le dit ; remise, elle n'envoie rien.
        [TestCaseSource(nameof(DECISIONS))] public void Une_decision_se_tranche_a_la_souris(string cle)
        {
            var etat = PartieFigee.Etat(); var d = etat.Decisions.De(cle); Assert.That(d.Choix.Count, Is.GreaterThan(1)); var f = new FenetreAChoix(toile, etat, main); f.Decider(cle); JugesDeLEcran.Juger(toile, IDENTIFIANTS); Assert.That(f.Cadre.Find("En-tête/Titre").GetComponent<Text>().text, Is.EqualTo(d.Titre)); Assert.That(JugesDeLEcran.Montre(toile, d.Dit), Is.True); Assert.That(Ligne("Pour décider").Last(), Is.EqualTo(TexteDuMonde.Jours(d.Jours)));
            Assert.That(f.Cadre.sizeDelta.y, Is.LessThan(toile.rect.height - 120), "la fenêtre sort de l'écran"); Assert.That(DefautsDeLEcran.Coupes(f.Cadre), Is.Empty, "un mot de la fenêtre est coupé"); Assert.That(f.Valider(), Is.False, "une touche tranche une décision"); Cliquer(FenetreAChoix.PLUS_TARD); Assert.That(f.Ouverte, Is.False); Assert.That(main.Depot.EnVol, Is.False);
            foreach (var c in d.Choix)
            {
                f.Decider(cle); var g = c.Geste; Assert.That(Bulle(g.Nom), Does.StartWith(g.Bulle.Titre)); var ecrits = JugesDeLEcran.Commande(toile, g.Nom).GetComponentsInChildren<Text>().Where(t => t.enabled).Select(t => t.text).ToList(); Assert.That(ecrits, Does.Contain(g.Libelle)); foreach (var x in c.Cases) Assert.That(ecrits, Does.Contain(x.Texte), g.Nom);
                if (g.Refus != null) { Eteinte(g.Nom, g.Refus); f.Fermer(); continue; } pagesOuvertes.Clear(); Cliquer(g.Nom); Assert.That(f.Ouverte, Is.False); if (g.Vers != null) { Assert.That(pagesOuvertes, Is.EqualTo(new[] { g.Vers.Quoi == PageServie.DETTES ? PagesDuPays.ECONOMIE + " / " + PagesDuPays.DETTES : g.Vers.Quoi == Destination.ARMEES ? PagesDuPays.ARMEES : PagesDuPays.DIPLOMATIE })); Assert.That(main.Depot.EnVol, Is.False); continue; }
                PartieFigee.Attendre(() => { main.Depot.Pas(); return !main.Depot.EnVol; }); Assert.That(ordres, Is.EqualTo(new[] { g.Intention })); ordres.Clear();
            }
        }
        // Le monde l'a tranchée autrement : la fenêtre se ferme seule. Une lecture qui manque, elle, ne la ferme pas.
        [Test] public void Une_decision_qui_ne_se_pose_plus_se_ferme()
        {
            var etat = PartieFigee.Etat(); var f = new FenetreAChoix(toile, etat, main); f.Decider("offre:0"); etat.Lire(PartieFigee.Lire(PartieFigee.Lecture(d => Objet(d["decisions"]).Remove("decisions")))); f.Afficher(); Assert.That(etat.Decisions, Is.Null); Assert.That(f.Ouverte, Is.True, "une lecture manquée ferme la décision"); Assert.That(JugesDeLEcran.Montre(toile, MotsDuPays.EN_LECTURE), Is.True);
            etat.Lire(PartieFigee.Lire(PartieFigee.Lecture())); f.Afficher(); Assert.That(f.Cle, Is.EqualTo("offre:0")); etat.Lire(PartieFigee.Lire(PartieFigee.Lecture(d => Liste(d["decisions"], "decisions").RemoveAll(x => (string)Objet(x)["cle"] == "offre:0")))); f.Afficher(); Assert.That(f.Ouverte, Is.False, "une décision tranchée reste ouverte"); f.Decider("offre:0"); Assert.That(f.Ouverte, Is.False, "une décision inconnue s'ouvre");
        }
        [Test] public void Un_choix_refuse_dit_pourquoi()
        {
            var etat = PartieFigee.Etat(d => Objet(Liste(Liste(d["decisions"], "decisions").Single(x => (string)Objet(x)["cle"] == "offre:0"), "choix")[0], "geste")["refus"] = REFUS); new FenetreAChoix(toile, etat, main).Decider("offre:0"); Eteinte("Accepter la paix", REFUS);
        }
        // Un ordre qui engage attend sa confirmation, au clic ou par Entrée ; renoncer n'envoie rien.
        [Test] public void Un_ordre_grave_se_confirme_ou_s_abandonne()
        {
            var f = new FenetreAChoix(toile, PartieFigee.Etat(), main); main.Demander = f.Demander; void Demander() => main.Confirmer("g", PageDeProvince.DECLARER, "AlertesEtOrdres/defi", null, IntentionsDeGuerre.Declarer(SAVOIE, "grande-10"), "Guerre déclarée");
            Demander(); JugesDeLEcran.Juger(toile, IDENTIFIANTS); Assert.That(ordres, Is.Empty); Cliquer("Renoncer"); Assert.That(f.Ouverte, Is.False); Assert.That(main.Depot.EnVol, Is.False); Demander(); Assert.That(f.Valider(), Is.True); Assert.That(f.Ouverte, Is.False); Parti("declarer_guerre", ("cible", "grande-10")); Assert.That(f.Valider(), Is.False, "Entrée renvoie un ordre déjà parti");
        }

        // --- L'écran entier et le menu -------------------------------------------------------------------------------------------------------------

        // Chaque décision s'ouvre une fois, la plus pressée d'abord, et le temps s'arrête ; remise à plus tard, elle attend parmi les alertes, et ne se rouvre pas dans l'écran d'une autre vue.
        [Test] public void Une_decision_neuve_s_ouvre_une_fois_et_arrete_le_temps()
        {
            var partie = PartieFigee.Lire(PartieFigee.Lecture()); var reglees = new List<double>(); var temps = new ReglageDuTemps { JoursParSeconde = () => 2, Regler = reglees.Add }; EcranDuPays Ecran() { var e = new EcranDuPays(null, partie, temps, main.Depot); aJeter.Add(e.Objet); return e; }
            var carte = Ecran(); foreach (string cle in DECISIONS) { reglees.Clear(); carte.Afficher(); Assert.That(carte.Fenetre.Cle, Is.EqualTo(cle)); Assert.That(reglees, Is.EqualTo(new[] { 0d }), cle); carte.Afficher(); Assert.That(carte.Fenetre.Cle, Is.EqualTo(cle), "une autre décision prend la place"); Assert.That(carte.Reculer(), Is.True); }
            carte.Afficher(); Assert.That(carte.Fenetre.Ouverte, Is.False); var ville = Ecran(); ville.Afficher(); Assert.That(ville.Fenetre.Ouverte, Is.False, "une décision remise se rouvre"); Assert.That(ville.Etat.Decisions.Decisions.Select(d => d.Cle), Is.EqualTo(DECISIONS));
            foreach (var (sorte, cle) in new[] { ("evenement", "evenement:famine:60"), ("appel", "demande:0"), ("offre", "offre:0") }) { Clic(ville.Alertes.Cadre.Cast<Transform>().First(t => t.name == ville.Etat.Alertes.Alertes.First(a => a.Sorte == sorte).Nom), PointerEventData.InputButton.Left); Assert.That(ville.Fenetre.Cle, Is.EqualTo(cle), "l'alerte ne rouvre pas la décision"); ville.Fenetre.Fermer(); }
            // Tranchée, puis posée de nouveau un autre jour sous la même clé, elle se rouvre.
            partie = PartieFigee.Lire(PartieFigee.Lecture(d => Liste(d["decisions"], "decisions").RemoveAll(x => (string)Objet(x)["cle"] == "offre:0"))); ville = Ecran(); ville.Afficher(); Assert.That(ville.Fenetre.Ouverte, Is.False); partie = PartieFigee.Lire(PartieFigee.Lecture()); ville = Ecran(); ville.Afficher(); Assert.That(ville.Fenetre.Cle, Is.EqualTo("offre:0"));
        }
        // Une alerte mène là où l'on y répond.
        [Test] public void Une_alerte_mene_la_ou_l_on_y_repond()
        {
            var partie = PartieFigee.Lire(PartieFigee.Lecture()); var e = new EcranDuPays(null, partie, new ReglageDuTemps(), main.Depot); aJeter.Add(e.Objet); e.Main.Ouvrir = Inscrire; e.Main.Regarder = Inscrire; e.Main.Garder = gardees.Add; e.Main.Voir = vues.Add; Assert.That(PartieFigee.Remettre(e, () => e.Afficher()), Is.EqualTo(DECISIONS)); int suivies = 0;
            foreach (var a in e.Etat.Alertes.Alertes.Take(RangeeDAlertes.AU_PLUS)) { pagesOuvertes.Clear(); gardees.Clear(); vues.Clear(); e.Fenetre.Fermer(); Clic(e.Alertes.Cadre.Cast<Transform>().First(t => t.gameObject.activeSelf && t.name == a.Nom), PointerEventData.InputButton.Left); Assert.That(pagesOuvertes.Count + gardees.Count + (e.Fenetre.Ouverte ? 1 : 0), Is.EqualTo(1), a.Nom + " ne mène nulle part"); if (a.Cas[0].CellId is long c) Assert.That(vues, Is.EqualTo(new[] { c })); suivies++; } Assert.That(suivies, Is.GreaterThan(4));
        }
        // La fenêtre grandit, le monde en pause : les écrans se récrivent sans attendre une réponse du monde, et chaque texte tient encore dans sa boîte.
        [Test] public void A_une_autre_echelle_les_ecrans_du_pays_se_mesurent_a_neuf()
        {
            var e = new EcranDuPays(null, PartieFigee.Lire(PartieFigee.Lecture()), new ReglageDuTemps()); aJeter.Add(e.Objet); var affaires = new ListeDesAffaires(e.Cadre, e.Etat, main); e.Objet.GetComponent<CanvasScaler>().enabled = false;
            void Montrer() { e.Afficher(); affaires.Afficher(); } string[] Hors(Transform de) => DefautsDeLEcran.Debordent(de);
            e.Toile.scaleFactor = 1 / 3f; Montrer(); Assert.That(affaires.Cadre.gameObject.activeSelf, Is.True); Assert.That(Hors(e.Cadre), Is.Empty);
            e.Toile.scaleFactor = 1; Assert.That(Hors(affaires.Cadre), Is.Not.Empty, "échantillon vide : ces textes gardent leur largeur d'une échelle à l'autre");
            Montrer(); Assert.That(Hors(e.Cadre), Is.Empty);
        }
        [Test] public void Le_menu_change_la_taille_de_l_interface_et_s_en_souvient()
        {
            var e = new EcranDuPays(null, PartieFigee.Lire(PartieFigee.Lecture()), new ReglageDuTemps()); aJeter.Add(e.Objet); var echelle = e.Objet.GetComponent<CanvasScaler>(); Assert.That(echelle.referenceResolution, Is.EqualTo(EcranDuPays.REFERENCE)); e.Afficher(); e.Fenetre.Fermer(); e.Menu.Ouvrir(); toile = e.Cadre; JugesDeLEcran.Juger(e.Menu.Cadre, IDENTIFIANTS);
            Curseur("Taille de l'interface").value = 6; Assert.That(MenuDuJeu.Taille, Is.EqualTo(MenuDuJeu.TAILLE_MAXIMALE)); Assert.That(echelle.referenceResolution.y, Is.EqualTo(EcranDuPays.REFERENCE.y * 100 / MenuDuJeu.TAILLE_MAXIMALE).Within(.1f)); var suivant = new EcranDuPays(null, null, new ReglageDuTemps()); aJeter.Add(suivant.Objet); Assert.That(suivant.Objet.GetComponent<CanvasScaler>().referenceResolution, Is.EqualTo(echelle.referenceResolution), "l'écran suivant oublie la taille");
            Curseur("Volume").value = 30; Assert.That(AudioListener.volume, Is.EqualTo(.3f).Within(.001f)); Cliquer(MenuDuJeu.QUITTER); Assert.That(e.Fenetre.Ouverte, Is.True, "quitter se confirme"); Assert.That(e.Reculer(), Is.True); Assert.That(e.Menu.Ouvert, Is.True, "Échap ferme une chose à la fois"); Assert.That(e.Reculer(), Is.True); Assert.That(e.Menu.Ouvert, Is.False); Assert.That(e.Reculer(), Is.False);
        }

        // --- Le volet et le plan du bourg ----------------------------------------------------------------------------------------------------------

        // Un seul panneau à gauche : ouvrir une page ferme l'autre ; il s'arrête au bas de l'écran et défile au-delà.
        [Test] public void Le_volet_tient_une_page_a_la_fois_et_defile_au_dela_de_l_ecran()
        {
            var fermees = new List<string>(); int lignes = 3; Page Liste(string nom) => new Page(nom, "Cabinet/livre", "F1", new Onglet("Tout", "Cabinet/livre", f => { for (int i = 0; i < lignes; i++) f.Ligne("Cabinet/livre", nom + " " + i, "x"); })); var volet = new Volet(toile, new[] { Liste("Une"), Liste("Deux") }) { Change = p => fermees.Add(p?.Nom) };
            volet.Basculer("Une"); volet.Basculer("Deux"); Assert.That(volet.Montree.Nom, Is.EqualTo("Deux")); Assert.That(JugesDeLEcran.Montre(toile, "Une 0"), Is.False); Assert.That(fermees, Is.EqualTo(new[] { null, "Une" })); float courte = volet.Cadre.sizeDelta.y; var glisse = volet.Cadre.GetComponentInChildren<ScrollRect>(); Assert.That(glisse.vertical, Is.False);
            lignes = 80; volet.Recrire(); volet.Afficher(); Assert.That(volet.Cadre.sizeDelta.y, Is.GreaterThan(courte).And.LessThanOrEqualTo(toile.rect.height - Volet.Y - Volet.BAS)); Assert.That(glisse.vertical, Is.True); Assert.That(glisse.verticalScrollbar.gameObject.activeInHierarchy, Is.True); volet.Basculer("Deux"); Assert.That(volet.Montree, Is.Null); Assert.That(volet.Cadre.gameObject.activeSelf, Is.False);
        }

        // Une rue se trace chez soi : deux points au moins, et rien ne part avant qu'on confirme.
        [Test] public void Un_pays_garde_le_nom_que_l_accueil_lui_donne()
        {
            var etat = PartieFigee.Etat(); var tenus = PartieFigee.Lire(PartieFigee.Lecture()).Jouables.Donnees.Fiches.Where(f => etat.MaisonDuPays(f.Pays.Id) == f.Id).ToList(); Assert.That(tenus.Count(f => f.Regne.Count > 0), Is.GreaterThan(2), "échantillon vide : aucune maison ne tient deux pays");
            foreach (var f in tenus) Assert.That(etat.NomDe(f.Id), Is.EqualTo(f.Pays.Nom), f.Nom);
        }

        [Test] public void Une_rue_se_trace_chez_soi_puis_se_confirme()
        {
            var etat = PartieFigee.Etat(); DossierBourg Plan(long cellule) { var document = PartieFigee.Plan(cellule); var b = new DossierBourg(toile, etat, main, new LectureDossier(_ => Task.FromResult(document))); b.Ouvrir(cellule); b.Afficher(0); b.Afficher(0); Assert.That(b.Plan, Is.Not.Null, b.Absence); return b; }
            var bourg = Plan(CHAMBERY); JugesDeLEcran.Juger(toile, IDENTIFIANTS); bourg.Poser(Vector2.zero); Assert.That(bourg.Points, Is.Empty, "un clic pose un point hors d'un tracé"); Cliquer(DossierBourg.TRACER); bourg.Poser(new Vector2(-30, 40)); bourg.Afficher(0); Eteinte(DossierBourg.CONFIRMER, "Posez au moins deux points sur le plan."); bourg.Poser(new Vector2(10, 10)); bourg.Afficher(0); JugesDeLEcran.Juger(toile, IDENTIFIANTS); Assert.That(Ligne("Longueur").Last(), Is.EqualTo("50 m"));
            Assert.That(ordres, Is.Empty); Cliquer(DossierBourg.CONFIRMER); Parti("tracer_route", ("cell", CHAMBERY)); Assert.That(bourg.EnTrace, Is.False, "l'ordre reçu, le tracé finit"); bourg.Fermer(); Assert.That(bourg.Cadre.gameObject.activeSelf, Is.False); Plan(BOURG); Assert.That(Offerte(DossierBourg.TRACER), Is.False, "une rue se trace chez son vassal");
        }
    }
}
