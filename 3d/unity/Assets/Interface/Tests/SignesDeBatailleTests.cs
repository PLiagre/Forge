using System; using Object = UnityEngine.Object;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using System.Threading;
using Forge.Interface.Editor;
using Forge.Pont;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface.Tests
{
    // Les signes des batailles sur l'Europe relevée du vrai service, avec les armées que le même service y pose : où ils se tiennent, lesquels se montrent, et ce qu'ils disent.
    public sealed class SignesDeBatailleTests
    {
        const long AILLEURS = 10500; static readonly PointCarte CHAMBERY = new PointCarte(4002229.188, 2504008.383), LYON = new PointCarte(3919078.92, 2530754.34), PLUS_LOIN = new PointCarte(4080000, 2600000);
        const float K = EuropeDeCarte.ECRAN_PX / CalquesCarte.ECRAN_DE_REFERENCE_PX; EuropeDeCarte europe; double horloge = 1000; EtatDuPays etat;
        [OneTimeSetUp] public void Poser() => europe = new EuropeDeCarte();
        [OneTimeTearDown] public void Fermer() => europe?.Dispose();

        static Dictionary<string, object> O(object v) => (Dictionary<string, object>)v;
        static List<object> Batailles(Dictionary<string, object> moment) => (List<object>)O(moment["guerres"])["batailles"];
        // Une bataille de plus dans un moment : celle d'un autre moment, à cette place, il y a tant de jours, entre ces maisons.
        static void Ajouter(Dictionary<string, object> moment, string modele, double id, double cellule, PointCarte ou, double jours = 0, params string[] maisons)
        {
            var b = O(Batailles(BatailleFigee.Moment(modele))[0]); b["identifiant"] = id; b["cell_id"] = cellule; var p = O(b["point"]); p["x_m"] = ou.X; p["y_m"] = ou.Y; b["tick"] = (double)O(moment["guerres"])["tick"] - jours; var camps = (List<object>)b["camps"]; for (int i = 0; i < maisons.Length; i++) O(camps[i])["maison"] = maisons[i]; Batailles(moment).Add(b);
        }
        // Le monde à ce moment : ses armées sur la carte, ses batailles aux signes.
        void Lire(string moment, Action<Dictionary<string, object>> changer = null)
        {
            var armees = BatailleFigee.Armees(moment); europe.Guerre.LecteurGuerres = () => Lecture<GuerresLues>.De(armees); for (int i = 0; i < 4; i++) { europe.Guerre.Pas(horloge); PartieFigee.Attendre(() => !europe.Guerre.LectureEnVol); europe.Guerre.Pas(horloge); horloge += CarteDeLaGuerre.PERIODE_S; }
            etat = BatailleFigee.Etat(moment, changer); europe.Calques.Batailles.Lire(etat); europe.Calques.Batailles.SousLaSouris = null;
        }
        // La vue au-dessus de Chambéry, `demi` km de part et d'autre ; les signes montrés, dans leur ordre.
        IReadOnlyList<(long bataille, Rect place)> Voir(float demi) { europe.Voir(europe.Ici(CHAMBERY), demi); return europe.Calques.Batailles.Places; }
        Vector2 ALEcran(PointCarte p) => europe.Carte.camera.WorldToScreenPoint(europe.Carte.transform.TransformPoint(europe.Carte.PositionSurLaCarte(p, 0f).Value));
        RectTransform[] Signes => europe.Racine.GetComponentsInChildren<RectTransform>(false).Where(t => t.name == SignesDeBataille.NOM).ToArray();
        static string Icone(RectTransform signe) => signe.GetComponentInChildren<RawImage>().texture.name;

        // Un signe se tient droit au-dessus de son champ : ni une armée, ni une plaque, ni un nom, ni un autre signe ne le touche.
        [TestCase(60f)] [TestCase(150f)] [TestCase(400f)] public void Un_signe_se_pose_au_dessus_de_son_champ_sans_rien_toucher(float demi)
        {
            Lire("rase_campagne", m => { Ajouter(m, "gagnee", 1, BatailleFigee.LYON, LYON); Ajouter(m, "gagnee", 2, AILLEURS, PLUS_LOIN, 0, "grande-1", "grande-2"); }); var places = Voir(demi); Assert.That(places.Select(p => p.bataille), Is.EqualTo(new[] { 0L, 2L, 1L })); Assert.That(Signes.Length, Is.EqualTo(3));
            var armees = new List<Vector3>(); europe.Guerre.PlacesDesArmees(europe.Carte.camera, armees); Assert.That(armees.Count, Is.GreaterThan(1), "échantillon vide : aucune armée"); var plaques = europe.Calques.PlacesDesNombres; Assert.That(plaques.Count, Is.GreaterThan(1), "échantillon vide : aucune plaque");
            foreach (var (id, place) in places)
            {
                Vector2 ici = ALEcran(etat.Bataille(id).Point); Vector2 taille = (id == 0 ? MatieresCabinet.FANION : Vector2.one * SignesDeBataille.COTE) * K; Assert.That(Vector2.Distance(place.size, taille), Is.LessThan(.01f), id + " n'a pas sa taille"); Assert.That(place.center.x, Is.EqualTo(ici.x).Within(1f), id + " n'est pas au droit de son champ"); Assert.That(place.yMin, Is.GreaterThan(ici.y), id + " est sous son champ");
                Assert.That(armees.Count(a => new Rect(a.x - a.z, a.y - a.z, 2 * a.z, 2 * a.z).Overlaps(place)), Is.Zero, id + " couvre une armée"); Assert.That(plaques.Count(r => r.Overlaps(place)), Is.Zero, id + " couvre une plaque"); Assert.That(places.Count(p => p.place.Overlaps(place)), Is.EqualTo(1), id + " touche un autre signe"); Assert.That(europe.Calques.PlacesDesVilles.Count(r => r.Overlaps(place)), Is.Zero, id + " couvre un nom");
            }
            // Contre-épreuve : là où il se poserait sans rien regarder, celui de Chambéry toucherait les armées qui s'y battent.
            var pose = places[0].place; pose.y = ALEcran(CHAMBERY).y + 30 * K; Assert.That(plaques.Any(r => r.Overlaps(pose)) || armees.Any(a => new Rect(a.x - a.z, a.y - a.z, 2 * a.z, 2 * a.z).Overlaps(pose)), Is.True, "échantillon vide : rien n'est sous le signe");
        }
        [Test] public void De_tres_loin_seule_reste_celle_qui_attend()
        {
            Lire("rase_campagne", m => Ajouter(m, "gagnee", 1, BatailleFigee.LYON, LYON)); Assert.That(Voir(150).Count, Is.EqualTo(2), "échantillon vide"); Assert.That(Voir(1200).Select(p => p.bataille), Is.EqualTo(new[] { 0L })); Assert.That(europe.Guerre.DeTresLoin, Is.GreaterThanOrEqualTo(.5f)); Assert.That(Signes.Length, Is.EqualTo(1), "un signe caché se montre encore");
        }

        // Celles des dix derniers jours ; de plusieurs au même endroit, la plus neuve ; jamais une bataille dérobée. Chacune à son signe.
        [Test] public void Les_batailles_recentes_se_montrent_a_leur_signe()
        {
            void Placer(Dictionary<string, object> m) { Ajouter(m, "perdue", 1, BatailleFigee.LYON, LYON, 3); Ajouter(m, "gagnee", 2, BatailleFigee.LYON, LYON, 2); Ajouter(m, "gagnee", 3, AILLEURS, PLUS_LOIN, SignesDeBataille.JOURS, "grande-1", "grande-2"); Ajouter(m, "gagnee", 4, 10434, new PointCarte(4040000, 2560000), SignesDeBataille.JOURS + 1); Ajouter(m, "attaquee", 5, 10322, new PointCarte(4030000, 2450000)); O(Batailles(m).Last())["etat"] = EngagementLu.DEROBEE; O(Batailles(m).Last())["retient"] = false; O(Batailles(m).Last())["derobade"] = 1d; O(Batailles(m).Last()).Remove("se_derober"); }
            Lire("rase_campagne", Placer); Assert.That(etat.Affaires.Batailles.Count, Is.EqualTo(6), "échantillon vide"); Assert.That(Voir(150).Select(p => p.bataille), Is.EqualTo(new[] { 0L, 2L, 3L })); Assert.That(Signes.Select(Icone), Is.EqualTo(new[] { "bataille", "victoire", "melee" })); Lire("perdue"); Voir(150); Assert.That(Signes.Select(Icone), Is.EqualTo(new[] { "defaite" })); Lire("siege"); Assert.That(Voir(150), Is.Empty); Assert.That(Signes, Is.Empty);
        }

        // Sous la souris, un signe se trouve et s'éclaire ; à côté, il n'y a rien.
        [Test] public void Le_signe_sous_la_souris_se_trouve_et_s_eclaire()
        {
            Lire("rase_campagne", m => Ajouter(m, "gagnee", 1, BatailleFigee.LYON, LYON)); var signes = europe.Calques.Batailles; foreach (var (id, place) in Voir(150).ToArray()) { Assert.That(signes.Sous(place.center), Is.EqualTo(id)); Assert.That(signes.Sous(place.center + Vector2.up * place.height), Is.Null); }
            bool Eclat(RectTransform s) => s.Find("Éclat").GetComponent<Image>().enabled; Sprite Fond(RectTransform s) => s.GetComponent<Image>().sprite; Assert.That(Signes.Any(Eclat), Is.False); Sprite plaque = Fond(Signes[1]); Assert.That(Fond(Signes[0]), Is.EqualTo(MatieresCabinet.De(Plaque.FanionDanger)));
            signes.SousLaSouris = 0; europe.Peindre(); Assert.That(Signes.Select(Eclat), Is.EqualTo(new[] { true, false })); signes.SousLaSouris = 1; europe.Peindre(); Assert.That(Signes.Any(Eclat), Is.False); Assert.That(Fond(Signes[1]), Is.EqualTo(MatieresCabinet.De(Plaque.Choisi)).And.Not.EqualTo(plaque)); signes.SousLaSouris = null; europe.Peindre(); Assert.That(Fond(Signes[1]), Is.EqualTo(plaque));
        }
    }

    // Le cabinet quand une bataille attend : son signe se clique et se survole avant la terre et l'armée qu'il surplombe, et la carte s'ouvre là où l'on s'est battu.
    public sealed class CabinetEnGuerreTests : BancDeGuerre
    {
        // Un port que rien n'écoute : la partie est celle du moment figé.
        const int PORT_MORT = 1; const BindingFlags PRIVE = BindingFlags.NonPublic | BindingFlags.Instance; GameObject racine; CabinetDeCarte cabinet; CarteDessinee carte; CalquesCarte calques; Camera camera; RenderTexture texture;
        [TearDown] public void Fermer() { if (racine == null) return; if (camera != null) camera.targetTexture = null; Object.DestroyImmediate(texture); carte.Arreter(); Object.DestroyImmediate(racine); racine = null; typeof(PassageALaBataille).GetField("retour", BindingFlags.NonPublic | BindingFlags.Static).SetValue(null, null); }

        // Une terre carrée de vingt km autour de ce point.
        static CelluleDeCarte Terre(long id, double x, double y) { var anneau = new[] { new PointCarte(x - 10000, y - 10000), new PointCarte(x + 10000, y - 10000), new PointCarte(x + 10000, y + 10000), new PointCarte(x - 10000, y + 10000), new PointCarte(x - 10000, y - 10000) }; return new CelluleDeCarte(id, new[] { new PolygoneDeCarte(anneau, new IEnumerable<PointCarte>[0]) }, null, null, new VilleDeCarte[0]); }
        static readonly CelluleDeCarte SAVOIE_, LYONNAIS; static CabinetEnGuerreTests() { SAVOIE_ = Terre(CHAMBERY, 4002229.188, 2504008.383); LYONNAIS = Terre(LYON, 3919078.92, 2530754.34); }
        // Le cabinet construit sur ces deux terres, à ce moment du monde, vu d'en haut.
        void Ouvrir(string moment, (long bataille, long cellule)? retour = null)
        {
            typeof(PassageALaBataille).GetField("retour", BindingFlags.NonPublic | BindingFlags.Static).SetValue(null, retour); racine = new GameObject("Carte de contrôle", typeof(CarteDessinee), typeof(HorlogeDeCarte), typeof(FicheDeCellule)); carte = racine.GetComponent<CarteDessinee>(); carte.port = PORT_MORT; cabinet = racine.AddComponent<CabinetDeCarte>(); cabinet.Construire(); calques = racine.GetComponent<CalquesCarte>();
            var lue = new CarteLue(2, new[] { SAVOIE_, LYONNAIS }); carte.Montrer(lue, new FormesLues(null, lue.Cellules.Select(c => new FormeDeCellule(c.CellId, c.Contour, new[] { new FormeDeLieu(0, c.Contour) })))); Assert.That(carte.CellulesPosees, Is.EqualTo(2), "la carte témoin n'est pas posée");
            typeof(CarteDessinee).GetProperty("Vue").GetSetMethod(true).Invoke(carte, new object[] { new VueDeCarte(new Bounds(Vector3.zero, new Vector3(8000f, 1f, 6000f)), 1.6f) }); camera = new GameObject("caméra témoin").AddComponent<Camera>(); camera.transform.SetParent(racine.transform, false); camera.orthographic = true; texture = new RenderTexture(1600, 900, 16); camera.targetTexture = texture; carte.camera = camera;
            typeof(CarteDeLaGuerre).GetProperty("Terres").GetSetMethod(true).Invoke(racine.GetComponent<CarteDeLaGuerre>(), new object[] { PartieFigee.Carte() }); cabinet.Partie = PartieFigee.Lire(BatailleFigee.Partie(moment)); ecran = cabinet.Ecran; Passe();
        }
        // Quelques images du cabinet ; ce que l'écran demande au monde revient.
        void Passe() { var avant = SynchronizationContext.Current; SynchronizationContext.SetSynchronizationContext(null); try { for (int i = 0; i < 10; i++) { ecran.Lire(1 + .001 * i); cabinet.Afficher(); Thread.Sleep(3); } } finally { SynchronizationContext.SetSynchronizationContext(avant); } }
        // Vu d'en haut, au-dessus de Chambéry ; rend la place du signe. La première image relève les noms de la carte, la seconde pose ce qui s'y écrit.
        Rect Regarder() { camera.transform.SetPositionAndRotation(carte.PositionSurLaCarte(ecran.Etat.QuiAttend.Point, 0f).Value + Vector3.up * 100f, Quaternion.Euler(90, 0, 0)); camera.orthographicSize = 60; racine.GetComponent<CarteDeLaGuerre>().SuivreLaVue(); for (int i = 0; i < 2; i++) typeof(CalquesCarte).GetMethod("LateUpdate", PRIVE).Invoke(calques, null); return calques.Batailles.Places.Single().place; }
        bool Clic(CelluleDeCarte sous, Vector2 ici) => cabinet.Noter(ici, true, false, false, sous) | cabinet.Noter(ici, false, true, false, sous);

        [Test] public void Un_clic_sur_le_signe_ouvre_la_bataille_et_pas_la_terre()
        {
            Ouvrir("rase_campagne"); Assert.That(ecran.Bataille.Montree, Is.EqualTo(0), "la bataille qui attend ne s'ouvre pas"); ecran.Bataille.Fermer(); ecran.Fenetre.Fermer(); Passe(); ecran.Fenetre.Fermer(); Rect signe = Regarder(); Assert.That(Clic(SAVOIE_, signe.center), Is.True); cabinet.Afficher(); Assert.That(ecran.Bataille.Montree, Is.EqualTo(0)); Assert.That(cabinet.Retenue, Is.Null, "le clic choisit aussi la terre");
            // À côté, c'est la terre. Et quand une armée attend qu'on lui montre où marcher, la terre passe devant le signe.
            ecran.Bataille.Fermer(); Assert.That(Clic(SAVOIE_, signe.center + Vector2.up * 2 * signe.height), Is.True); Assert.That((cabinet.Retenue, ecran.Bataille.Ouverte), Is.EqualTo((SAVOIE_, false))); cabinet.Relacher(); cabinet.Armee.Choisir(0); cabinet.Afficher(); JugesDeLEcran.Commande(cabinet.Armee.Cadre, FicheDArmee.MARCHER).onClick.Invoke(); Assert.That(cabinet.Armee.EnVisee, Is.True); Assert.That(Clic(LYONNAIS, signe.center), Is.True); Assert.That((cabinet.Armee.Visee, ecran.Bataille.Ouverte), Is.EqualTo(((long?)LYON, false)));
        }
        // Le signe éclairé, l'infobulle dit la bataille ; ni la terre ni l'armée sous lui ne s'éclairent.
        [Test] public void Le_survol_du_signe_dit_la_bataille()
        {
            Ouvrir("rase_campagne"); ecran.Bataille.Fermer(); Rect signe = Regarder(); void Survoler(Vector2 ici) => typeof(CabinetDeCarte).GetMethod("Survoler", PRIVE).Invoke(cabinet, new object[] { ici }); var bulle = racine.GetComponent<InfobulleDeTerre>(); Survoler(signe.center); Assert.That(calques.Batailles.SousLaSouris, Is.EqualTo(0)); Assert.That(racine.GetComponent<CarteDeLaGuerre>().SousLaSouris, Is.Null);
            Assert.That(bulle.Bataille()?.Identifiant, Is.EqualTo(0)); string dit = bulle.DeLaBataille(bulle.Bataille()).EnTexte; Assert.That(dit, Does.StartWith("Bataille à Chambéry").And.Contain("Savoie : ").And.Contain("France : ")); Assert.That(TexteDuMonde.Interdit(dit, IDENTIFIANTS), Is.Null); Survoler(signe.center + Vector2.up * 2 * signe.height); Assert.That((calques.Batailles.SousLaSouris, bulle.Bataille()), Is.EqualTo(((long?)null, (EngagementLu)null)));
        }

        // Au retour du champ, le bilan se montre et la vue se pose sur la terre où l'on s'est battu ; ouverte d'elle-même, la carte va au siège.
        [Test] public void Au_retour_du_champ_la_carte_montre_le_bilan_la_ou_l_on_s_est_battu()
        {
            Vector2 Sur(CelluleDeCarte t) { var p = t.Contour[0].Exterieur.ToArray(); var v = carte.PositionSurLaCarte(new PointCarte((p.Min(q => q.X) + p.Max(q => q.X)) / 2, (p.Min(q => q.Y) + p.Max(q => q.Y)) / 2), 0f).Value; return new Vector2(v.x, v.z); }
            Ouvrir("prise", (0, LYON)); Assert.That(ecran.Bataille.Montree, Is.EqualTo(0)); Assert.That(ecran.Bataille.Cadre.Find("En-tête/Titre").GetComponent<Text>().text, Is.EqualTo("Victoire à Lyon")); Assert.That(Vector2.Distance(carte.Vue.Vise, Sur(LYONNAIS)), Is.LessThan(.1f)); Assert.That(carte.Vue.Demi, Is.EqualTo(CabinetDeCarte.DEMI_SUR_UN_LIEU_KM).Within(1e-3f));
            Fermer(); Ouvrir("prise"); Assert.That(ecran.Bataille.Ouverte, Is.False); Assert.That(Vector2.Distance(carte.Vue.Vise, Sur(LYONNAIS)), Is.GreaterThan(50f), "contre-épreuve : la vue va toujours à Lyon"); Assert.That(carte.Vue.Demi, Is.EqualTo(CabinetDeCarte.DEMI_SUR_LE_SIEGE_KM).Within(1e-3f));
        }
    }
}
