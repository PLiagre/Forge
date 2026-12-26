using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading;
using Forge.Pont;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.UI;
using Object = UnityEngine.Object;

namespace Forge.Interface.Tests
{
    // Le panneau de la province du vrai cabinet, nourri de la réponse figée du service (`provinces-savoie.json`) : ce qu'il écrit, ce qu'il
    // grise et pourquoi, ce que chaque clic envoie au monde, et rien qui se chevauche.
    public sealed class PanneauDeProvinceTests
    {
        const string SAVOIE = "grande-12"; const long CHAMBERY = 10433;
        GameObject racine; CabinetDeCarte cabinet; PanneauDeProvince panneau; LecturePartie partie; double maintenant;
        readonly List<string> deposes = new List<string>(); readonly List<(long, string)> lectures = new List<(long, string)>(); Func<long, string, Lecture<ProvinceLue>> reponse; Func<string, RecuIntention> recu;

        [SetUp] public void Ouvrir()
        {
            racine = new GameObject("Carte de contrôle", typeof(CarteDessinee), typeof(HorlogeDeCarte), typeof(FicheDeCellule), typeof(ReperesDeDepart));
            cabinet = racine.AddComponent<CabinetDeCarte>(); cabinet.Construire(); panneau = racine.GetComponent<PanneauDeProvince>();
            partie = new LecturePartie(() => null, _ => null, () => null, _ => null); cabinet.Partie = partie;
            deposes.Clear(); lectures.Clear(); maintenant = 0; reponse = (c, m) => Figee(m == null ? "sans_maison" : "chambery"); recu = _ => RecuIntention.AccepteeAu(35);
            panneau.Lire = (c, m) => { lock (lectures) lectures.Add((c, m)); return reponse(c, m); }; panneau.Deposer = json => { lock (deposes) deposes.Add(json); return recu(json); };
        }
        [TearDown] public void Fermer() { racine.GetComponent<CarteDessinee>().Arreter(); Object.DestroyImmediate(racine); }

        static Lecture<ProvinceLue> Figee(string nom)
        {
            var brute = (Dictionary<string, object>)LecteurJson.LireObjet(File.ReadAllText("Assets/ForgeLocal3D/Pont/Tests/provinces-savoie.json"))[nom]; return ClientProvince.Relire(ClientProvinceEcrit(brute), (long)(double)brute["cell_id"]);
        }
        static string ClientProvinceEcrit(object v) => v == null ? "null" : v is string s ? "\"" + s.Replace("\\", "\\\\").Replace("\"", "\\\"") + "\"" : v is double d ? d.ToString("R", System.Globalization.CultureInfo.InvariantCulture)
            : v is List<object> l ? "[" + string.Join(",", l.Select(ClientProvinceEcrit)) + "]" : "{" + string.Join(",", ((Dictionary<string, object>)v).Select(p => "\"" + p.Key + "\":" + ClientProvinceEcrit(p.Value))) + "}";
        static void Poser(object cible, string nom, object valeur) => cible.GetType().GetProperty(nom).GetSetMethod(true).Invoke(cible, new[] { valeur });
        static CelluleDeCarte Terre(long id, string relief = "montagne")
        {
            var anneau = new[] { new PointCarte(0, 0), new PointCarte(1, 0), new PointCarte(1, 1), new PointCarte(0, 0) };
            return new CelluleDeCarte(id, new[] { new PolygoneDeCarte(anneau, new IEnumerable<PointCarte>[0]) }, null, null, new VilleDeCarte[0], relief: relief);
        }
        void Jouer(string maison, long siege = CHAMBERY, bool batie = true, string refusDeLaLevee = "la levée est fermée : aucune caserne achevée dans votre capitale")
        {
            var jour = new DateDuMonde(1400, 36); var pays = new IdentiteDePays("puissance-20", "Savoie");
            Poser(partie, "Monde", Lecture<MondeAvecMaisonLu>.De(new MondeAvecMaisonLu(new MondeLu(35, jour, 0, new CelluleDuMonde[0]), maison)));
            Poser(partie, "Maison", Lecture<MaisonLue>.De(new MaisonLue(maison, "Savoie", new SiegeDeMaison(siege, 0, "Chambéry", new PointCarte(1, 2)), new[] { new LieuTenu(siege, 0) }, new Dictionary<string, string>())));
            Poser(partie, "Jouables", Lecture<JouablesLus>.De(new JouablesLus(35, jour, new[] { new FicheJouable(maison, "Savoie", "grande maison", 2, pays, new[] { pays }, new SiegeJouable("Chambéry", "Chambéry", siege), null,
                batie ? new VilleJouable(true, "3d/unity/Assets/Ville témoin.unity", null) : new VilleJouable(false, null, "la ville de Constantinople n'est pas encore bâtie en 3D")) })));
            Poser(partie, "Ordres", Lecture<OrdresDeGuerre>.De(new OrdresDeGuerre(maison, 35, jour, new LeveeLue(refusDeLaLevee, new[] { new LieuDeLevee(siege, 0, 1173) }, 90000, 1000, 2.5, null), null, new OrdresDUneArmee[0])));
            cabinet.Afficher();
        }
        void Garder(long cellule = CHAMBERY, string relief = "montagne") { cabinet.Garder(Terre(cellule, relief)); Lire(); cabinet.Afficher(); }
        // Joue les pas du panneau jusqu'à ce que lecture et dépôt soient rendus.
        void Lire()
        {
            for (int i = 0; i < 400; i++) { panneau.Pas(maintenant += 0.001); if (!panneau.LectureEnVol && !panneau.DepotEnVol) break; Thread.Sleep(5); }
            panneau.Pas(maintenant += 0.001); Assert.That(panneau.LectureEnVol || panneau.DepotEnVol, Is.False, "la lecture ne rend pas");
        }
        // Une commande porte un texte de son nom : c'est elle qui se trouve.
        Transform Trouver(string nom) { var t = panneau.Panneau.GetComponentsInChildren<Transform>(true).Where(x => x.name == nom).ToArray(); return t.SingleOrDefault(x => x.GetComponent<Button>() != null) ?? t.Single(); }
        string Ecrit(string nom) => Trouver(nom).GetComponent<Text>().text;
        Button Bouton(string nom) => Trouver(nom).GetComponent<Button>();
        string Phrase(string nom) => Trouver(nom).GetComponent<Infobulle>().Phrase;
        string Etat(string batiment) => Trouver("Bâtir : " + batiment).Find("État").GetComponent<Text>().text;
        string Mesure(string nom) => Trouver(nom).Find("Valeur").GetComponent<Text>().text;

        [Test] public void La_province_du_joueur_se_lit_d_un_regard()
        {
            Jouer(SAVOIE); Garder(); var p = Figee("chambery").Donnees;
            Assert.That(panneau.Panneau.gameObject.activeInHierarchy, Is.True); Assert.That(Ecrit(PanneauDeProvince.PROVINCE), Is.EqualTo("Chambéry")); Assert.That(Ecrit(PanneauDeProvince.PAYS), Does.EndWith("Maison de Savoie"));
            Assert.That(Mesure("Habitants"), Is.EqualTo(TexteDuMonde.Nombre(p.Habitants))); Assert.That(Mesure("Réserve"), Is.EqualTo("7 mois")); Assert.That(Mesure("Relief"), Is.EqualTo("Montagne"));
            Assert.That(Ecrit("Grain récolté"), Is.EqualTo(TexteDuMonde.Masse(p.Grain.RecolteKg.Value))); Assert.That(Ecrit("Grain mangé"), Is.EqualTo(TexteDuMonde.Masse(p.Grain.MangeKg)));
            // Les deux barres sont à la même échelle : la plus longue remplit son rail.
            float recolte = ((RectTransform)Trouver("Barre du récolté")).sizeDelta.x, mange = ((RectTransform)Trouver("Barre du mangé")).sizeDelta.x;
            Assert.That(Mathf.Max(recolte, mange), Is.EqualTo(350).Within(.01)); Assert.That(recolte / mange, Is.EqualTo(p.Grain.RecolteKg.Value / p.Grain.MangeKg).Within(1e-3));
            Assert.That(new[] { "Grange", "Moulin", "Marché", "Caserne" }.Select(Etat), Is.EqualTo(new[] { PanneauDeProvince.EN_PLACE, "En chantier", PanneauDeProvince.ORDRE_DONNE, "2,40 t" }));
            Assert.That(Trouver("Modificateur 1").gameObject.activeSelf, Is.True); Assert.That(Trouver(PanneauDeProvince.SANS_MODIFICATEUR).gameObject.activeSelf, Is.False);
            // Aucun identifiant ni nombre nu dans une phrase, et aucune phrase dans le panneau : rien de plus long qu'un nom ou un titre.
            var bulles = panneau.Panneau.GetComponentsInChildren<Infobulle>().Select(i => i.Phrase).ToArray(); Assert.That(bulles.Length, Is.GreaterThan(12));
            foreach (string b in bulles) Assert.That(TexteDuMonde.Interdit(b, SAVOIE, "10433") ?? TexteDuMonde.SansUnite(b), Is.Null, b);
            foreach (var t in panneau.Panneau.GetComponentsInChildren<Text>()) Assert.That(t.text.Contains("\n") || t.text.Length > 60, Is.False, "une page de texte : « " + t.text + " »");
        }

        [Test] public void Un_geste_impossible_est_grise_et_dit_pourquoi()
        {
            Jouer(SAVOIE); Garder();
            Assert.That(Bouton("Bâtir : Caserne").interactable, Is.False); Assert.That(Phrase("Bâtir : Caserne"), Does.Contain("Il manque ").And.Contain(" de grain à votre grenier."));
            Assert.That(Bouton(PanneauDeProvince.LEVER).interactable, Is.False); Assert.That(Phrase(PanneauDeProvince.LEVER), Does.StartWith("La levée est fermée"));
            Jouer(SAVOIE, refusDeLaLevee: null); Lire(); Assert.That(Bouton(PanneauDeProvince.LEVER).interactable, Is.True, "la levée ouverte reste grisée");
            // Une province de vassal : tout y est refusé, et la capitale du joueur n'y est pas.
            reponse = (c, m) => Figee("vassal"); long vassale = Figee("vassal").Donnees.CellId; Garder(vassale);
            foreach (string nom in new[] { "Bâtir : Caserne", "Bâtir : Grange", "Bâtir : Marché", "Bâtir : Moulin", PanneauDeProvince.AMELIORER }) { Assert.That(Bouton(nom).interactable, Is.False, nom); Assert.That(Phrase(nom), Does.Contain("Ce bourg est à votre vassal"), nom); }
            Assert.That(Trouver(PanneauDeProvince.VILLE).gameObject.activeSelf || Trouver(PanneauDeProvince.DECLARER).gameObject.activeSelf, Is.False); Assert.That(Phrase(PanneauDeProvince.LEVER), Does.StartWith(PanneauDeProvince.LA_CAPITALE_SEULE));
            // Chez un autre : la guerre prend la place de la levée, permise pour la raison servie.
            reponse = (c, m) => Figee("france"); Garder(Figee("france").Donnees.CellId);
            Assert.That(Bouton(PanneauDeProvince.DECLARER).gameObject.activeSelf && Bouton(PanneauDeProvince.DECLARER).interactable && !Trouver(PanneauDeProvince.LEVER).gameObject.activeSelf, Is.True); Assert.That(Phrase(PanneauDeProvince.DECLARER), Is.EqualTo(Figee("france").Donnees.Declaration.Raison));
            Bouton(PanneauDeProvince.DECLARER).onClick.Invoke(); Assert.That(racine.GetComponent<DossierGuerre>().Feuillet.Ouvert, Is.True, "« Déclarer la guerre » n'ouvre pas le feuillet de la guerre");
        }

        [Test] public void Un_clic_batit_ou_ameliore_une_seule_fois()
        {
            Jouer(SAVOIE); var libre = Figee("chambery").Donnees; var caserne = libre.Batiments.Single(b => b.Nature == "caserne"); caserne.Refus = null; libre.Amelioration.Refus = null; reponse = (c, m) => Lecture<ProvinceLue>.De(libre); Garder();
            using var porte = new ManualResetEventSlim(false); recu = _ => { porte.Wait(5000); caserne.Etat = EtatDuBatiment.Commande; return RecuIntention.AccepteeAu(35); };
            Assert.That(Bouton("Bâtir : Caserne").interactable, Is.True); Bouton("Bâtir : Caserne").onClick.Invoke(); Bouton("Bâtir : Caserne").onClick.Invoke();
            Assert.That(Bouton("Bâtir : Caserne").interactable || Bouton(PanneauDeProvince.AMELIORER).interactable, Is.False, "un geste en route laisse les autres actifs"); int avant = lectures.Count; porte.Set(); Lire(); Lire();
            Assert.That(deposes, Is.EqualTo(new[] { ClientProvince.Batir(SAVOIE, CHAMBERY, "caserne") })); Assert.That(lectures.Count, Is.GreaterThan(avant), "le geste reçu ne relit pas la province"); Assert.That(Etat("Caserne"), Is.EqualTo(PanneauDeProvince.ORDRE_DONNE));
            recu = _ => RecuIntention.Refusee(400, "pas assez de points de Plume : 6 points demandés, 5 points disponibles"); Bouton(PanneauDeProvince.AMELIORER).onClick.Invoke(); Lire();
            Assert.That(deposes.Last(), Is.EqualTo(ClientProvince.Ameliorer(SAVOIE, CHAMBERY))); Assert.That(panneau.MessageAffiche, Is.EqualTo("Refusé : pas assez de points de Plume : 6 points demandés, 5 points disponibles"));
            Garder(7); Assert.That(panneau.MessageAffiche, Is.Empty, "le refus suit une autre province");
        }

        [Test] public void La_capitale_mene_a_sa_ville()
        {
            var chargees = new List<string>(); var passage = racine.AddComponent<PassageALaCapitale>(); passage.ChargerScene = nom => chargees.Add(nom);
            Jouer("grande-15", batie: false); Garder(); Assert.That(Trouver(PanneauDeProvince.VILLE).gameObject.activeSelf, Is.True); Assert.That(Bouton(PanneauDeProvince.VILLE).interactable, Is.False);
            Assert.That(Phrase(PanneauDeProvince.VILLE), Is.EqualTo("La ville de Constantinople n'est pas encore bâtie en 3D."));
            Jouer(SAVOIE); Lire(); Assert.That(Bouton(PanneauDeProvince.VILLE).interactable, Is.True); Bouton(PanneauDeProvince.VILLE).onClick.Invoke(); Assert.That(chargees, Is.EqualTo(new[] { "Ville témoin" }));
        }

        [Test] public void Une_lecture_d_une_autre_province_ne_se_montre_pas_et_une_panne_se_dit()
        {
            Jouer(SAVOIE); using var porte = new ManualResetEventSlim(false); reponse = (c, m) => { if (c == CHAMBERY) porte.Wait(5000); return c == CHAMBERY ? Figee("chambery") : Figee("vassal"); };
            cabinet.Garder(Terre(CHAMBERY)); panneau.Pas(maintenant += 1); long vassale = Figee("vassal").Donnees.CellId; cabinet.Garder(Terre(vassale)); panneau.Pas(maintenant += .01); porte.Set(); Lire();
            Assert.That(panneau.Montree.CellId, Is.EqualTo(vassale)); Assert.That(Ecrit(PanneauDeProvince.PROVINCE), Is.EqualTo(Figee("vassal").Donnees.Nom)); Assert.That(lectures.Last(), Is.EqualTo((vassale, SAVOIE)));
            reponse = (c, m) => Lecture<ProvinceLue>.Absent("province : service absent"); maintenant += 5; Lire(); Assert.That(panneau.MessageAffiche, Is.EqualTo("Province non lue : province : service absent")); Assert.That(panneau.Montree.CellId, Is.EqualTo(vassale), "une panne vide le panneau");
            // Avant que la maison soit servie, la province se lit sans geste.
            Garder(CHAMBERY); reponse = (c, m) => Figee(m == null ? "sans_maison" : "chambery"); Poser(partie, "Monde", Lecture<MondeAvecMaisonLu>.De(new MondeAvecMaisonLu(new MondeLu(0, new DateDuMonde(1400, 1), 0, new CelluleDuMonde[0]), null))); Lire();
            Assert.That(panneau.Montree.Maison, Is.Null); Assert.That(Bouton(PanneauDeProvince.AMELIORER).interactable, Is.False); Assert.That(Phrase(PanneauDeProvince.AMELIORER), Is.EqualTo(PanneauDeProvince.CHOIX_EN_ATTENTE));
        }

        [TestCase(0.4, "Rien")] [TestCase(-12, "Rien")] [TestCase(1, "1 jour")] [TestCase(59.9, "59 jours")] [TestCase(60, "2 mois")] [TestCase(216.3, "7 mois")]
        public void Une_reserve_se_dit_en_jours_puis_en_mois(double jours, string dite) => Assert.That(PanneauDeProvince.Duree(jours), Is.EqualTo(dite));

        [TestCase(0.1125, "+11 %")] [TestCase(-0.078, "-8 %")] [TestCase(0.0045, "+0,5 %")] [TestCase(-0.3, "-30 %")]
        public void Un_effet_s_arrondit_sur_sa_plaque(double fraction, string ecrit) => Assert.That(PanneauDeProvince.PourCent(fraction).Replace(' ', ' '), Is.EqualTo(ecrit));

        static Rect Zone(Transform t) { var c = new Vector3[4]; ((RectTransform)t).GetWorldCorners(c); return Rect.MinMaxRect(c.Min(v => v.x), c.Min(v => v.y), c.Max(v => v.x), c.Max(v => v.y)); }
        // Chaque pièce qui se lit ou se clique, à toute province figée : dans le panneau, le panneau dans l'écran au-dessus de « Ma capitale », et aucune sur une autre.
        [TestCase("chambery", SAVOIE)] [TestCase("vassal", SAVOIE)] [TestCase("france", SAVOIE)] [TestCase("sans_maison", null)]
        public void Rien_ne_se_chevauche(string nom, string maison)
        {
            Jouer(maison ?? "grande-1"); if (maison == null) Poser(partie, "Monde", Lecture<MondeAvecMaisonLu>.De(new MondeAvecMaisonLu(new MondeLu(0, new DateDuMonde(1400, 1), 0, new CelluleDuMonde[0]), null)));
            reponse = (c, m) => Figee(nom); cabinet.Garder(Terre(Figee(nom).Donnees.CellId)); Lire(); panneau.Panneau.gameObject.SetActive(true); Canvas.ForceUpdateCanvases();
            var pieces = panneau.Panneau.GetComponentsInChildren<Text>().Where(t => t.text.Length > 0).Select(t => t.transform).Concat(panneau.Panneau.GetComponentsInChildren<RawImage>().Select(i => i.transform)).ToArray(); Assert.That(pieces.Length, Is.GreaterThan(15));
            Rect cadre = Zone(panneau.Panneau); float bas = Zone(panneau.Panneau.parent.Find(CabinetDeCarte.CAPITALE)).yMax; Assert.That(cadre.yMin, Is.GreaterThanOrEqualTo(bas), "le panneau descend sur « Ma capitale »");
            for (int i = 0; i < pieces.Length; i++)
            {
                Rect a = Zone(pieces[i]); Assert.That(a.xMin >= cadre.xMin && a.xMax <= cadre.xMax && a.yMin >= cadre.yMin && a.yMax <= cadre.yMax, Is.True, pieces[i].name + " sort du panneau");
                var texte = pieces[i].GetComponent<Text>(); if (texte != null && !texte.resizeTextForBestFit) Assert.That(texte.preferredWidth, Is.LessThanOrEqualTo(texte.rectTransform.sizeDelta.x + .5f), "« " + texte.text + " » déborde");
                for (int j = i + 1; j < pieces.Length; j++) Assert.That(Rect.MinMaxRect(a.xMin + .6f, a.yMin + .6f, a.xMax - .6f, a.yMax - .6f).Overlaps(Zone(pieces[j])), Is.False, pieces[i].name + " recouvre " + pieces[j].name);
            }
        }
    }
}
