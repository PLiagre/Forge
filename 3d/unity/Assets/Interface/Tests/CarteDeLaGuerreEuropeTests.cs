using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using Forge.Pont.Tests;
using NUnit.Framework;
using UnityEngine;

namespace Forge.Interface.Tests
{
    // Les noms des pays sur l'Europe entière relevée du vrai service, et les noms des villes qui se rangent autour d'eux.
    public sealed class CarteDeLaGuerreEuropeTests
    {
        EuropeDeCarte europe;
        [OneTimeSetUp] public void Poser() => europe = new EuropeDeCarte();
        [OneTimeTearDown] public void Fermer() => europe?.Dispose();
        static TerresDeLaCarte Terres => EuropeDeTest.TerresEurope;

        // Chaque pays qui tient une terre et que le monde nomme a son nom sur la carte, celui servi ; aucun nom de pays dessiné
        // n'est celui d'une dynastie : la maison d'un pays qui porte un autre nom qu'elle (« Luxembourg », « Valois »), quand
        // aucun pays servi ne porte ce nom (la Poméranie est un pays et le nom de la maison de l'Union de Kalmar).
        [Test] public void Chaque_pays_tenant_porte_son_nom_et_jamais_celui_d_une_maison()
        {
            var tenants = new HashSet<string>(Terres.Terres.Select(t => t.Pays).Where(p => p != null));
            var nommes = Terres.Pays.Where(p => tenants.Contains(p.Id) && p.Nom != null).ToList();
            Assert.That(nommes.Count, Is.GreaterThan(50), "échantillon vide : trop peu de pays tenants nommés");
            var ecrits = europe.Guerre.NomsDesPays.ToDictionary(n => n.Pays);
            foreach (var p in nommes) Assert.That(ecrits.TryGetValue(p.Id, out NomCourbe nom) ? nom.Texte : null, Is.EqualTo(p.Nom), p.Id + " n'a pas son nom servi sur la carte");
            Assert.That(ecrits.Keys.All(tenants.Contains), Is.True, "un pays sans terre a un nom sur la carte");
            var pays = new HashSet<string>(Terres.Pays.Select(p => p.Nom).Where(n => n != null));
            var dynasties = new HashSet<string>(Terres.Pays.Where(p => p.Maison?.Nom != null && p.Maison.Nom != p.Nom && !pays.Contains(p.Maison.Nom)).Select(p => p.Maison.Nom));
            Assert.That(dynasties, Does.Contain("Luxembourg").And.Contain("Valois"), "échantillon vide : les dynasties de la Bohême et de la France ne sont pas servies");
            var fautifs = europe.Guerre.NomsDesPays.Where(n => dynasties.Contains(n.Texte)).Select(n => n.Pays + " « " + n.Texte + " »").ToList();
            Assert.That(fautifs, Is.Empty, "un nom de dynastie est dessiné comme nom de pays");
            // La dynastie s'écrit en petit sous son pays, jamais en grand.
            NomCourbe boheme = europe.Guerre.NomsDesPays.Single(n => n.Texte == "Bohême");
            Assert.That(boheme.Maison?.Texte, Is.EqualTo(Terres.MaisonDuPays(boheme.Pays).Nom)); Assert.That(boheme.Maison.Corps, Is.LessThan(boheme.Corps));
        }

        // Une terre prise ne récrit que les noms des deux pays qui la perdent et la gagnent ; et l'image n'attend pas leurs tracés, qui se font à côté.
        [Test] public void Une_terre_prise_ne_recrit_que_deux_noms_sans_arreter_l_image()
        {
            const string PERDANT = "puissance-3", GAGNANT = "puissance-20"; CarteDeLaGuerre guerre = europe.Guerre; TerrainDeCarte terrain = europe.Carte.Terrain; CarteLue lue = europe.Carte.Lue; double t = 1000;
            // Sert ces terres, attend ce qui s'en tire, et rend les millisecondes que prend l'image où elles se posent.
            double Servir(TerresDeLaCarte terres)
            {
                guerre.LecteurTerres = () => Lecture<TerresDeLaCarte>.De(terres); guerre.Pas(t += CarteDeLaGuerre.PERIODE_S); var fin = System.DateTime.UtcNow.AddSeconds(60); while (guerre.LectureEnVol && System.DateTime.UtcNow < fin) System.Threading.Thread.Sleep(5);
                Assert.That(guerre.LectureEnVol, Is.False, "les terres ne se lisent pas"); var pose = System.Diagnostics.Stopwatch.StartNew(); guerre.Pas(t); return pose.Elapsed.TotalMilliseconds;
            }
            long prise = CouleursDesPays.LieuxQuiSeTouchent(terrain, lue).SelectMany(l => new[] { (l.terre, l.autreTerre), (l.autreTerre, l.terre) }).First(p => Terres.PaysDe(p.Item1) == PERDANT && Terres.PaysDe(p.Item2) == GAGNANT).Item1;
            var neuves = new TerresDeLaCarte(Terres.Tick + 1, Terres.Date, Terres.Pays, Terres.Terres.Select(x => x.CellId == prise ? new TerreLue(x.CellId, x.Maitre, GAGNANT, x.Maison, x.AutresPays) : x));
            var avant = guerre.NomsDesPays.ToDictionary(n => n.Pays); var royaumes = guerre.NomsDesRoyaumes.ToDictionary(n => n.Pays); int version = guerre.Version;
            try
            {
                double pose = Servir(neuves); Assert.That(guerre.Version, Is.EqualTo(version + 1), "échantillon vide : la terre prise ne se pose pas"); Assert.That(guerre.Terres, Is.SameAs(neuves));
                var recrits = guerre.NomsDesPays.Where(n => !avant.TryGetValue(n.Pays, out NomCourbe sien) || !ReferenceEquals(sien, n)).Select(n => n.Pays).ToList(); Assert.That(recrits, Is.SupersetOf(new[] { PERDANT }).And.SubsetOf(new[] { PERDANT, GAGNANT }), "les noms récrits ne sont pas ceux des pays que la terre touche");
                var tetes = new[] { PERDANT, GAGNANT, Terres.SuzerainDe(PERDANT), Terres.SuzerainDe(GAGNANT) }; Assert.That(royaumes.Count, Is.GreaterThan(10), "échantillon vide"); Assert.That(guerre.NomsDesRoyaumes.Where(n => !royaumes.TryGetValue(n.Pays, out NomCourbe sien) || !ReferenceEquals(sien, n)).Select(n => n.Pays), Is.SubsetOf(tetes), "un royaume que la terre ne touche pas se récrit");
                // Le tracé des noms, joué ici, dit ce que l'image attendrait s'il se faisait sur son fil.
                var ids = Terres.Pays.Select(p => p.Id).ToList(); int[] desLieux = Enumerable.Range(0, terrain.NombreDeLieux).Select(l => ids.IndexOf(neuves.PaysDuLieu(lue.Cellules[terrain.CelluleDuLieu(l)].CellId, terrain.RangDuLieu(l)))).ToArray();
                var montre = System.Diagnostics.Stopwatch.StartNew(); Assert.That(TraceDesNoms.Tracer(terrain, desLieux).Count, Is.GreaterThan(50), "échantillon vide"); double trace = montre.Elapsed.TotalMilliseconds;
                Assert.That(pose, Is.LessThan(trace / 2), "l'image attend " + pose.ToString("0") + " ms, et le tracé des noms en prend " + trace.ToString("0"));
            }
            finally { Servir(Terres); }
            Assert.That(guerre.NomsDesPays.Select(n => n.Pays), Is.EqualTo(avant.Keys), "la terre rendue, les pays ne se nomment plus pareil");
        }

        // Un vassal servi qui tient une terre écrit sous son nom « vassal de » son suzerain, tel que le monde le nomme ; un pays sans suzerain n'écrit rien.
        // De loin la ligne est trop petite pour se lire ; de près, là où le nom du pays se lit encore, elle se lit.
        [Test] public void Un_vassal_ecrit_sous_son_nom_de_qui_il_releve_et_seulement_de_pres()
        {
            var tenants = new HashSet<string>(Terres.Terres.Select(t => t.Pays).Where(p => p != null));
            var ecrits = europe.Guerre.NomsDesPays.ToDictionary(n => n.Pays);
            var vassaux = Terres.Pays.Where(p => p.Suzerain != null && tenants.Contains(p.Id) && ecrits.ContainsKey(p.Id)).ToList();
            Assert.That(vassaux.Count, Is.GreaterThan(0), "échantillon vide : aucun vassal servi ne tient une terre et n'a de nom dessiné");
            foreach (var p in vassaux)
            {
                string attendu = NomsCourbes.Vassalite(Terres.NomDuPays(p.Suzerain));
                Assert.That(ecrits[p.Id].Vassalite?.Texte, Is.EqualTo(attendu), p.Id + " n'écrit pas de quel pays il relève");
            }
            Assert.That(ecrits.Values.Where(n => Terres.SuzerainDe(n.Pays) == null && n.Vassalite != null).Select(n => n.Texte), Is.Empty, "un pays sans suzerain écrit une vassalité");
            Assert.That(europe.Guerre.NomsDesPays.Count(n => n.Vassalite != null), Is.EqualTo(vassaux.Count(p => NomsCourbes.Vassalite(Terres.NomDuPays(p.Suzerain)) != null)), "échantillon vide ou trop plein : le compte des vassalités écrites n'est pas celui des vassaux au suzerain nommé");
            NomCourbe guyenne = ecrits["puissance-42"], bourgogne = ecrits["puissance-40"], france = ecrits["puissance-3"];
            Assert.That((guyenne.Vassalite?.Texte, bourgogne.Vassalite?.Texte, france.Vassalite?.Texte), Is.EqualTo(("vassal d'Angleterre", "vassal de France", (string)null)));
            // De loin, la ligne est trop petite pour se lire ; de près, la Guyenne se lit encore et sa vassalité avec elle.
            europe.Voir(Vector2.zero, 1500f); Assert.That(guyenne.Vassalite.Opacite, Is.Zero, "la vassalité de la Guyenne se lit sur toute l'Europe"); Assert.That(guyenne.Vassalite.Rendu.enabled, Is.False);
            const float DEMI = 100f;
            europe.Voir(guyenne.Trace.Centre, DEMI);
            Assert.That(guyenne.Opacite, Is.GreaterThan(0f), "échantillon vide : le nom de la Guyenne ne se lit pas à " + DEMI + " km (" + guyenne.CorpsPx + " px)");
            Assert.That(guyenne.Vassalite.Opacite, Is.GreaterThan(0f), "la vassalité de la Guyenne ne se lit pas à " + DEMI + " km : " + guyenne.Vassalite.CorpsPx + " px, le nom " + guyenne.CorpsPx + " px, la maison " + guyenne.Maison?.CorpsPx + " px");
            Assert.That(guyenne.Vassalite.Rendu.enabled, Is.True);
        }

        // Quand la vue monte encore, les noms des vassaux s'effacent, puis celui de leur suzerain se couche sur toutes les terres qui relèvent de lui, jamais les deux à la fois ; et les capitales des
        // vassaux partent avec leurs noms. Un souverain que rien n'agrandit garde le sien.
        [Test] public void De_tres_loin_on_ne_lit_que_les_royaumes_et_leurs_capitales()
        {
            float Demi(float kmParPixel) => kmParPixel * CalquesCarte.ECRAN_DE_REFERENCE_PX / 2f; string Suzerain(string pays) => Terres.SuzerainDe(pays); const string FRANCE = "puissance-3";
            NomCourbe france = europe.Guerre.NomsDesPays.Single(n => n.Pays == FRANCE), royaume = europe.Guerre.NomsDesRoyaumes.Single(n => n.Pays == FRANCE); Assert.That(royaume.Corps, Is.GreaterThan(france.Corps), "le royaume, avec ses vassaux, n'écrit pas plus grand que le pays seul");
            var vassaux = europe.Guerre.NomsDesPays.Where(n => Suzerain(n.Pays) != null).ToList(); var seuls = europe.Guerre.NomsDesPays.Where(n => Suzerain(n.Pays) == null && europe.Guerre.NomsDesRoyaumes.All(r => r.Pays != n.Pays)).ToList(); Assert.That(vassaux.Count > 10 && seuls.Count > 10, Is.True, "échantillon vide");
            bool Lisible(NomCourbe n) => n.Opacite > 0f && !n.Masque; int Capitales(bool deVassaux) => europe.Villes.Capitales.Count(c => c.figurine.gameObject.activeSelf && c.pays.All(p => Suzerain(p) != null) == deVassaux);
            try
            {
                europe.Voir(france.Trace.Centre, Demi(CarteDeLaGuerre.ROYAUMES_DE) - 5f); Assert.That(europe.Guerre.DeTresLoin, Is.Zero); Assert.That(vassaux.Count(Lisible), Is.GreaterThan(3), "échantillon vide : aucun vassal ne se lit sous le seuil"); Assert.That(Capitales(true), Is.GreaterThan(3), "échantillon vide"); Assert.That(europe.Guerre.NomsDesRoyaumes.Where(Lisible), Is.Empty, "un royaume se lit avant que la vue ne monte");
                for (int k = 0; k <= 10; k++) { europe.Voir(france.Trace.Centre, Mathf.Lerp(Demi(CarteDeLaGuerre.ROYAUMES_DE), Demi(CarteDeLaGuerre.ROYAUMES_A), k / 10f)); Assert.That(Lisible(royaume) && (Lisible(france) || vassaux.Any(v => Suzerain(v.Pays) == FRANCE && Lisible(v))), Is.False, "au pas " + k + ", la France s'écrit deux fois"); }
                europe.Voir(france.Trace.Centre, Demi(CarteDeLaGuerre.ROYAUMES_A) + 5f); Assert.That(europe.Guerre.DeTresLoin, Is.EqualTo(1f)); Assert.That(vassaux.Where(Lisible).Select(n => n.Texte), Is.Empty, "un vassal se lit encore"); Assert.That((Lisible(royaume), Lisible(france)), Is.EqualTo((true, false)));
                Assert.That(Capitales(true), Is.Zero, "la capitale d'un vassal reste"); Assert.That(Capitales(false), Is.GreaterThan(5), "les capitales des souverains sont parties"); Assert.That(seuls.Count(Lisible), Is.GreaterThan(0), "un souverain sans vassal a perdu son nom");
            }
            finally { europe.Voir(Vector2.zero, 1500f); }
        }

        // La vue la plus lointaine montre toute la carte : les dix plus grands royaumes s'y lisent, chacun d'un seul nom, écrit
        // plus sur ses terres que sur la mer, et aucune capitale montrée ne le couvre.
        [Test] public void Vus_de_tout_en_haut_les_plus_grands_royaumes_se_lisent()
        {
            TerrainDeCarte t = europe.Carte.Terrain; var tailles = new Dictionary<string, long>(); string Tete(string id) { for (string s = Terres.SuzerainDe(id); s != null; s = Terres.SuzerainDe(s)) id = s; return id; }
            for (int l = 0; l < t.NombreDeLieux; l++) { string id = Terres.PaysDuLieu(europe.Carte.Lue.Cellules[t.CelluleDuLieu(l)].CellId, t.RangDuLieu(l)); if (id == null) continue; id = Tete(id); tailles.TryGetValue(id, out long n); tailles[id] = n + t.TexelsDuLieu(l); }
            var grands = tailles.OrderByDescending(x => x.Value).Take(10).Select(x => x.Key).ToList(); Assert.That(grands.Select(Terres.NomDuPays), Has.Member("Union de Kalmar").And.Member("Ottomans").And.Member("France"), "échantillon vide");
            var boite = new Bounds(); boite.SetMinMax(new Vector3(t.Coin.x, 0f, t.Coin.y), new Vector3(t.Coin.x + t.Largeur * t.Pas, 0f, t.Coin.y + t.Hauteur * t.Pas)); var vue = new VueDeCarte(boite, 16f / 9f);
            try
            {
                europe.Voir(vue.Centre, vue.DemiMax); Assert.That(europe.Guerre.DeTresLoin, Is.EqualTo(1f));
                var lus = grands.Select(p => europe.Guerre.NomLu(p)).ToList(); TestContext.Out.WriteLine(string.Join(", ", lus.Select(n => n.Texte + " " + n.CorpsPx.ToString("0.0") + " px")));
                Assert.That(lus.Where(n => n.Opacite < 0.5f || n.Masque).Select(n => n.Texte + " (" + n.CorpsPx.ToString("0.0") + " px)"), Is.Empty, "un grand royaume ne se lit pas");
                Assert.That(grands.Where(p => europe.Guerre.NomsDesPays.Concat(europe.Guerre.NomsDesRoyaumes).Count(n => n.Pays == p && n.Opacite > 0f) != 1).Select(Terres.NomDuPays), Is.Empty, "un royaume s'écrit deux fois");
                bool ChezLui(string pays, Vector2 p) { ushort n = t.LieuEn(p.x, p.y); if (n == 0) return false; string id = Terres.PaysDuLieu(europe.Carte.Lue.Cellules[t.CelluleDuLieu(n - 1)].CellId, t.RangDuLieu(n - 1)); return id != null && Tete(id) == pays; }
                (int chezLui, int toutes) SurSesTerres(NomCourbe nom) { var ecrites = nom.Compose.Lettres.Where((l, i) => !char.IsWhiteSpace(nom.Ecrit[i])).ToList(); return (ecrites.Count(l => ChezLui(nom.Pays, l.Point)), ecrites.Count); }
                Assert.That(lus.Select(n => (n.Texte, ou: SurSesTerres(n))).Where(n => 2 * n.ou.chezLui < n.ou.toutes).Select(n => n.Texte + " (" + n.ou.chezLui + " lettres sur " + n.ou.toutes + ")"), Is.Empty, "un royaume s'écrit hors de ses terres");
                var lettres = new List<Rect>(); foreach (NomCourbe nom in lus) europe.Guerre.Ecriture.Places(europe.Carte.camera, nom, lettres); var capitales = europe.Villes.EmprisesDesCapitales; Assert.That(capitales.Count, Is.GreaterThan(10), "échantillon vide : plus de capitale");
                Assert.That(capitales.Count(c => lettres.Any(l => l.Overlaps(c))), Is.Zero, "une capitale montrée couvre le nom d'un royaume");
            }
            finally { europe.Voir(Vector2.zero, 1500f); }
        }

        // Le nom du pays du joueur se lit de la vue de l'Europe entière, où un pays aussi petit se cache : le Duché de Bar, joué, s'agrandit
        // jusqu'à un corps lisible ; sans joueur, il se cache comme les autres.
        [Test] public void Le_nom_du_pays_du_joueur_se_lit_sur_toute_l_Europe()
        {
            NomCourbe bar = europe.Guerre.NomsDesPays.Single(n => n.Pays == "seigneurie-1");
            try
            {
                europe.Voir(Vector2.zero, 1500f);
                Assert.That(bar.Opacite, Is.Zero, "échantillon vide : le Duché de Bar se lit sur toute l'Europe sans être joué (" + bar.CorpsPx + " px)");
                europe.Guerre.LecteurDuJoueur = () => "seigneurie-1"; Assert.That(europe.Guerre.PaysDuJoueur, Is.EqualTo("seigneurie-1"));
                europe.Voir(Vector2.zero, 1500f);
                Assert.That(bar.CorpsPx, Is.GreaterThanOrEqualTo(NomsCourbes.CORPS_DU_JOUEUR_PX - 0.5f), "le nom du joueur est trop petit pour se lire");
                Assert.That(bar.Opacite, Is.EqualTo(1f)); Assert.That(bar.Rendu.enabled && bar.Maillage.vertexCount > 0, Is.True, "le nom du joueur n'est pas dessiné");
                Assert.That(europe.Guerre.NomsDesPays.Where(n => n != bar && n.Agrandissement != 1f), Is.Empty, "un autre pays que celui du joueur s'agrandit");
            }
            finally { europe.Guerre.LecteurDuJoueur = null; europe.Voir(Vector2.zero, 1500f); }
            Assert.That(bar.Agrandissement, Is.EqualTo(1f), "le nom reste agrandi quand le joueur n'est plus ce pays");
        }

        // À toute distance, aucun nom de ville montré ne s'écrit sur une lettre d'un nom de pays ou de l'atlas lisible.
        [Test] public void Aucun_nom_de_ville_ne_s_ecrit_sur_un_nom_de_pays_lisible()
        {
            var vues = new[] { ("l'Europe", Vector2.zero, 1500f), ("la France", Centre("France"), 450f), ("l'Italie", Centre("Royaume de Naples", "Naples"), 350f), ("la Bohême", Centre("Bohême"), 250f) };
            int villes = 0, lettres = 0;
            foreach (var (ou, centre, demi) in vues)
            {
                europe.Voir(centre, demi);
                var pris = europe.LettresDesPays().Concat(europe.LettresDeLAtlas()).ToList(); var montrees = europe.Calques.PlacesDesVilles.ToList();
                villes += montrees.Count; lettres += pris.Count;
                var dePays = europe.LettresDesPays();
                foreach (Rect ville in montrees) Assert.That(pris.Any(l => l.Overlaps(ville)), Is.False, "sur " + ou + ", un nom de ville s'écrit sur la lettre d'un nom lisible : " + ville + (europe.Calques.PlacesDesCapitales.Contains(ville) ? " (une capitale)" : "") + (dePays.Any(l => l.Overlaps(ville)) ? " sur un pays" : " sur l'atlas : " + string.Join(", ", europe.Atlas.Noms.Where(n => { var ls = new List<Rect>(); europe.Atlas.Ecriture.Places(europe.Carte.camera, n, ls); return n.Opacite >= NomsCourbes.OPACITE_QUI_RESERVE && ls.Any(l => l.Overlaps(ville)); }).Select(n => n.Texte + " masqué " + n.Masque))));
            }
            Assert.That(villes, Is.GreaterThan(0), "échantillon vide : aucun nom de ville montré"); Assert.That(lettres, Is.GreaterThan(0), "échantillon vide : aucun nom lisible");
        }

        // Le centre du nom d'un pays servi, d'après le premier nom trouvé.
        Vector2 Centre(params string[] noms) => europe.Guerre.NomsDesPays.First(n => noms.Contains(n.Texte)).Trace.Centre;
    }

    // Les noms des pays sur les Détroits relevés du vrai service, avec les vraies formes de leurs lieux (`FormesDeTest.TerrainDetroits`) et
    // les terres de l'Europe : dans la cellule de Constantinople, des lieux byzantins côtoient des lieux ottomans.
    public sealed class NomsDesDetroitsTests
    {
        GameObject racine; CarteDessinee carte; CarteDeLaGuerre guerre;
        [OneTimeSetUp] public void Poser()
        {
            racine = new GameObject("Détroits témoins", typeof(CarteDessinee)); carte = racine.GetComponent<CarteDessinee>();
            var camera = new GameObject("Caméra témoin").AddComponent<Camera>(); camera.transform.SetParent(racine.transform, false);
            camera.orthographic = true; camera.nearClipPlane = 1f; camera.farClipPlane = 20000f; camera.transform.SetPositionAndRotation(new Vector3(0, 5000, 0), Quaternion.Euler(90, 0, 0)); carte.camera = camera;
            carte.Montrer(FormesDeTest.CarteDetroits, FormesDeTest.FormesDetroits);
            Assert.That(carte.CellulesPosees, Is.EqualTo(FormesDeTest.CarteDetroits.Cellules.Count), "les Détroits ne sont pas posés");
            guerre = racine.AddComponent<CarteDeLaGuerre>(); guerre.Installer();
            TerresDeLaCarte terres = EuropeDeTest.TerresEurope;
            guerre.LecteurTerres = () => Lecture<TerresDeLaCarte>.De(terres);
            guerre.LecteurGuerres = () => Lecture<GuerresLues>.De(new GuerresLues(terres.Tick, terres.Date, new GuerreLue[0], new ArmeeLue[0], new PriseLue[0], 0));
            double t = 0; var fin = System.DateTime.UtcNow.AddSeconds(60);
            while (System.DateTime.UtcNow < fin && (guerre.Couleurs == null || guerre.LectureEnVol || guerre.NomsDesPays.Count == 0)) { guerre.Pas(t); t += CarteDeLaGuerre.PERIODE_S; System.Threading.Thread.Sleep(20); }
            Assert.That(guerre.Couleurs != null && guerre.NomsDesPays.Count > 0, Is.True, "les pays des Détroits ne sont pas lus et nommés : " + guerre.AbsenceDesTerres);
        }
        [OneTimeTearDown] public void Fermer() { if (carte != null) { carte.camera.targetTexture = null; carte.Arreter(); } Object.DestroyImmediate(racine); }

        // Le pays du lieu sous un point de la carte, comme les couleurs le peignent ; null sur la mer.
        string PaysSous(Vector2 p)
        {
            TerrainDeCarte terrain = carte.Terrain; ushort n = terrain.LieuEn(p.x, p.y); if (n == 0) return null;
            return guerre.Terres.PaysDuLieu(carte.Lue.Cellules[terrain.CelluleDuLieu(n - 1)].CellId, terrain.RangDuLieu(n - 1));
        }

        // Chaque lettre du nom d'un pays qui tombe sur la terre tombe sur un lieu de ce pays : Byzance ne s'écrit plus sur la Thrace ottomane,
        // ni les Ottomans sur les lieux de Constantinople. Les deux pays sont écrits, et chacun pose des lettres chez lui.
        [Test] public void Chaque_lettre_du_nom_d_un_pays_tombe_sur_un_lieu_de_ce_pays()
        {
            var ecrits = guerre.NomsDesPays.ToDictionary(n => n.Pays);
            Assert.That(ecrits.Keys, Does.Contain("puissance-25").And.Contain("puissance-26"), "échantillon vide : Byzance ou les Ottomans ne sont pas écrits sur les Détroits");
            foreach (NomCourbe nom in guerre.NomsDesPays)
            {
                int chezSoi = 0; var ailleurs = new List<string>();
                for (int i = 0; i < nom.Ecrit.Length; i++)
                {
                    if (char.IsWhiteSpace(nom.Ecrit[i])) continue;
                    string pays = PaysSous(nom.Compose.Lettres[i].Point); if (pays == null) continue;
                    if (pays == nom.Pays) chezSoi++; else ailleurs.Add("« " + nom.Ecrit[i] + " » sur " + (guerre.Terres.NomDuPays(pays) ?? pays));
                }
                Assert.That(ailleurs, Is.Empty, nom.Texte + " s'écrit sur les lieux d'un autre pays");
                Assert.That(chezSoi, Is.GreaterThan(nom.Ecrit.Length / 2), nom.Texte + " ne pose presque aucune lettre sur ses lieux");
            }
        }
    }
}
