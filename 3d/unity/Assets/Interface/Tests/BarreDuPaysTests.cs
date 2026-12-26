using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface.Tests
{
    // Le bandeau du vrai cabinet, nourri de lectures figées : l'écu et le nom du pays, une icône et un nombre par ressource, la date et
    // l'allure du temps. Chaque nombre est celui que le monde a servi ; aucune phrase ne s'écrit dans le bandeau.
    public sealed class BarreDuPaysTests
    {
        const string JOUEUR = "seigneurie-42", AUTRE = "seigneurie-6";
        GameObject racine; CabinetDeCarte cabinet; LecturePartie partie;
        [SetUp] public void Ouvrir()
        {
            racine = new GameObject("Carte de contrôle", typeof(CarteDessinee), typeof(HorlogeDeCarte), typeof(FicheDeCellule), typeof(ReperesDeDepart));
            cabinet = racine.AddComponent<CabinetDeCarte>(); cabinet.Construire();
            partie = new LecturePartie(() => null, _ => null, () => null, _ => null); cabinet.Partie = partie;
        }
        [TearDown] public void Fermer() { racine.GetComponent<CarteDessinee>().Arreter(); Object.DestroyImmediate(racine); }

        static void Poser(object cible, string nom, object valeur) => cible.GetType().GetProperty(nom).GetSetMethod(true).Invoke(cible, new[] { valeur });
        static Lecture<MondeAvecMaisonLu> Monde(string maison, long tick = 1) => Lecture<MondeAvecMaisonLu>.De(new MondeAvecMaisonLu(new MondeLu(tick, new DateDuMonde(1400, tick + 1), 0, new CelluleDuMonde[0]), maison));
        static Lecture<ComptesDeMaison> Comptes(string id, double? grain = 41814.7, long tick = 1) => Lecture<ComptesDeMaison>.De(new ComptesDeMaison(
            new MaisonLue(id, "Savoie", new SiegeDeMaison(10, 0, "Siège", new PointCarte(1, 2)), new[] { new LieuTenu(10, 0) }, new Dictionary<string, string>()),
            null, 0.05, grain == null ? null : new Dictionary<string, double> { ["nourriture"] = grain.Value }, new FluxDeMaison(39287, 42197, 0, 5669, 0, 0, 0, null), tick));
        static Lecture<OrdresDeGuerre> Ordres(string id, string refus, params long[] hommes) => Lecture<OrdresDeGuerre>.De(new OrdresDeGuerre(id, 1, new DateDuMonde(1400, 2),
            new LeveeLue(refus, hommes.Select((h, i) => new LieuDeLevee(10, i, h)).ToList(), 90000, 1000, 2.5, null), null, new OrdresDUneArmee[0]));
        static Lecture<PaysLu> Pays(string id, long tick = 1, double concorde = 0, double droit = 50, double plume = 5, bool chef = true, bool sansDroit = false, params PoseLue[] poses)
        {
            var comp = chef ? new Dictionary<string, long> { ["gestion"] = 10, ["diplomatie"] = 4, ["guerre"] = 7 } : null;
            PointsLus P(string nom, string dit, double v, string domaine) => new PointsLus(nom, dit, v, 999, domaine, comp == null ? (double?)null : comp[domaine] * 0.5);
            var jauges = new Dictionary<string, JaugeLue> { ["concorde"] = new JaugeLue("Concorde", "si le pays tient ensemble : la stabilité", concorde, -3, 3, 0),
                ["renom"] = new JaugeLue("Renom", "ce qu'on dit du pays et de sa dynastie : le prestige", 12.34, 0, 100, 0) };
            if (!sansDroit) jauges["droit"] = new JaugeLue("Droit", "ce qui fonde le souverain : la légitimité", droit, 0, 100, 50);
            return Lecture<PaysLu>.De(new PaysLu(id, "Savoie", tick, new DateDuMonde(1400, tick + 1), jauges,
                new Dictionary<string, PointsLus> { ["plume"] = P("Plume", "administrer", plume, "gestion"), ["sceau"] = P("Sceau", "traiter", 0, "diplomatie"), ["epee"] = P("Épée", "combattre", 3.9, "guerre") },
                comp, chef ? null : "chef de la maison non connu : aucun point", poses));
        }
        static Lecture<JouablesLus> Jouables(string id, string pays) => Lecture<JouablesLus>.De(new JouablesLus(1, new DateDuMonde(1400, 2), new[] { new FicheJouable(id, "Savoie", "grande maison", 3,
            new IdentiteDePays("puissance-20", pays), new[] { new IdentiteDePays("puissance-20", pays) }, new SiegeJouable("Chambéry", "Chambéry", 10), null, new VilleJouable(false, null, "pas bâtie")) }));

        void Servir(string maison = JOUEUR, long tick = 1)
        {
            Poser(partie, "Monde", Monde(maison, tick)); Poser(partie, "Jouables", Jouables(maison, "Comté de Savoie")); Poser(partie, "Comptes", Comptes(maison, tick: tick));
            Poser(partie, "Pays", Pays(maison, tick)); Poser(partie, "Ordres", Ordres(maison, null, 1173, 1088)); cabinet.Afficher();
        }
        RectTransform Bandeau => (RectTransform)racine.transform.Find("Cabinet/" + CabinetDeCarte.BANDEAU);
        Transform Cellule(string nom) => Bandeau.Find(BarreDuPays.NOM + "/" + nom);
        string Valeur(string nom) => Cellule(nom).Find(BarreDuPays.VALEUR).GetComponent<Text>().text;
        string Phrase(string nom) => Cellule(nom).GetComponent<Infobulle>().Phrase;
        string[] Valeurs() => BarreDuPays.CELLULES.Select(Valeur).ToArray();
        bool Cellules => Bandeau.Find(BarreDuPays.NOM).gameObject.activeSelf;
        // Un enfant direct, par son nom : « Pause / Reprendre » porte une barre, que `Transform.Find` lirait comme un chemin.
        Transform Enfant(string nom) => Bandeau.Cast<Transform>().Single(t => t.name == nom);
        string Ecrit(string nom) => Enfant(nom).GetComponent<Text>().text;
        bool Sens(string nom) => Cellule(nom).Find("Signe").gameObject.activeSelf;

        [Test] public void Chaque_cellule_ecrit_le_nombre_servi_arrondi()
        {
            Servir();
            Assert.That(Ecrit(BarreDuPays.NOM_DU_PAYS), Is.EqualTo("Comté de Savoie")); Assert.That(Ecrit(BarreDuPays.SOUS_TITRE), Is.EqualTo("Maison de Savoie"));
            // 3,9 points ne s'arrondissent pas à quatre : ils n'en paieraient pas quatre.
            Assert.That(Cellules, Is.True); Assert.That(Valeurs(), Is.EqualTo(new[] { "41,8 t", "2\u00A0261", "0", "12", "50", "5", "0", "3" }));
            foreach (var nom in BarreDuPays.CELLULES)
            {
                Assert.That(Cellule(nom).GetComponentInChildren<RawImage>().texture, Is.Not.Null, nom + " : pas d'icône");
                Assert.That(TexteDuMonde.Interdit(Phrase(nom), JOUEUR) ?? TexteDuMonde.SansUnite(Phrase(nom)), Is.Null, Phrase(nom));
            }
            Assert.That(Phrase("Grain"), Does.StartWith("Votre grenier : 41,8 t de grain").And.Contain("Prélèvement : 5 % de la récolte"));
            Assert.That(Phrase("Hommes"), Does.StartWith("Hommes à lever : 2\u00A0261 hommes\nSous les armes : 0 homme"));
            Assert.That(Phrase("Droit"), Does.StartWith("Droit : 50 points, de 0 point à 100 points\nCe qui fonde le souverain : la légitimité."));
            Assert.That(Phrase("Plume"), Does.StartWith("Plume : 5 points, au plus 999 points\nAdministrer.\n+5 points par mois : gestion du chef, 10 points."));
        }

        // Le temps file : les lectures d'un même passage tombent de part et d'autre d'un jour. La valeur servie reste, elle ne clignote pas.
        [Test] public void Une_lecture_en_retard_d_un_jour_ne_vide_pas_la_barre()
        {
            Servir(); Poser(partie, "Monde", Monde(JOUEUR, 2)); cabinet.Afficher(); Assert.That(Valeur("Grain"), Is.EqualTo("41,8 t")); Assert.That(Valeur("Renom"), Is.EqualTo("12"));
            foreach (var nom in new[] { "Comptes", "Pays", "Ordres" }) Poser(partie, nom, null);
            cabinet.Afficher(); Assert.That(Valeur("Grain"), Is.EqualTo("41,8 t"), "une lecture en cours vide la barre");
            Poser(partie, "Comptes", Comptes(JOUEUR, 900)); cabinet.Afficher(); Assert.That(Valeur("Grain"), Is.EqualTo("900 kg"), "la valeur suivante n'est pas prise");
        }

        [Test] public void Une_valeur_non_servie_se_dit_absente_jamais_zero()
        {
            Servir();
            Poser(partie, "Comptes", Lecture<ComptesDeMaison>.Absent("refus témoin")); Poser(partie, "Ordres", Lecture<OrdresDeGuerre>.Absent("refus témoin")); Poser(partie, "Pays", Lecture<PaysLu>.Absent("refus témoin")); cabinet.Afficher();
            Assert.That(Valeurs().Distinct(), Is.EqualTo(new[] { BarreDuPays.ABSENTE })); foreach (var nom in BarreDuPays.CELLULES) Assert.That(Phrase(nom), Does.EndWith("Refus témoin."), nom);
            Poser(partie, "Comptes", Comptes(JOUEUR, null)); Poser(partie, "Pays", Pays(JOUEUR, sansDroit: true)); cabinet.Afficher();
            Assert.That(Valeur("Grain"), Is.EqualTo(BarreDuPays.ABSENTE)); Assert.That(Valeur("Droit"), Is.EqualTo(BarreDuPays.ABSENTE)); Assert.That(Valeur("Renom"), Is.EqualTo("12"), "une jauge absente tait les autres");
            Poser(partie, "Pays", Pays(JOUEUR, chef: false)); cabinet.Afficher(); Assert.That(Valeur("Plume"), Is.EqualTo("5")); Assert.That(Phrase("Plume"), Does.Contain("n'est pas connu").And.Not.Contain("+0"));
            // Une autre maison : rien de la précédente ne reste.
            Poser(partie, "Monde", Monde(AUTRE)); foreach (var nom in new[] { "Comptes", "Pays", "Ordres" }) Poser(partie, nom, null);
            Poser(partie, "Comptes", Comptes(JOUEUR)); cabinet.Afficher(); Assert.That(Valeurs().Distinct(), Is.EqualTo(new[] { BarreDuPays.ABSENTE }), "la barre montre les comptes d'une autre maison");
        }

        [Test] public void Sans_pays_la_barre_n_ecrit_aucun_nombre()
        {
            Poser(partie, "Monde", Monde(null)); cabinet.Afficher(); Assert.That(Ecrit(BarreDuPays.NOM_DU_PAYS), Is.EqualTo(BarreDuPays.SANS_PAYS)); Assert.That(Cellules, Is.False);
            Poser(partie, "Recu", RecuIntention.AccepteeAu(1)); cabinet.Afficher(); Assert.That(Ecrit(BarreDuPays.NOM_DU_PAYS), Is.EqualTo(BarreDuPays.CHOIX_RECU)); Assert.That(Cellules, Is.False);
            Servir(); Assert.That(Cellules, Is.True);
            Poser(partie, "Monde", Lecture<MondeAvecMaisonLu>.Absent("service coupé")); Poser(partie, "Jouables", null); cabinet.Afficher(); Assert.That(Ecrit(BarreDuPays.NOM_DU_PAYS), Is.EqualTo(BarreDuPays.PANNE)); Assert.That(Cellules, Is.False);
        }

        [Test] public void Une_jauge_qui_bouge_porte_son_signe_et_dit_depuis_quand()
        {
            Servir(); Assert.That(Sens("Concorde") || Sens("Droit"), Is.False);
            var depart = new PoseLue("departs", "Départs", 0.05, "concorde");
            Poser(partie, "Monde", Monde(JOUEUR, 2)); Poser(partie, "Pays", Pays(JOUEUR, 2, -1, 60, 5, true, false, depart)); cabinet.Afficher();
            Assert.That(Sens("Concorde") && Sens("Droit") && !Sens("Renom"), Is.True); Assert.That(Valeur("Concorde"), Is.EqualTo("-1"));
            Assert.That(Phrase("Concorde"), Does.Contain("Départs : +5 %").And.EndWith("En baisse depuis le 3 janvier 1400 : de 0 point à -1 point.")); Assert.That(Phrase("Droit"), Does.EndWith("En hausse depuis le 3 janvier 1400 : de 50 points à 60 points."));
            // Un monde repris plus tôt efface le sens.
            Poser(partie, "Monde", Monde(JOUEUR)); Poser(partie, "Pays", Pays(JOUEUR)); cabinet.Afficher(); Assert.That(Sens("Concorde") || Sens("Droit"), Is.False);
        }

        [Test] public void L_horloge_dit_la_date_la_pause_puis_les_crans_de_la_vitesse()
        {
            var horloge = racine.GetComponent<HorlogeDeCarte>(); Servir(); Assert.That(Ecrit(CabinetDeCarte.ALLURE), Is.Empty);
            Image[] Crans() => Bandeau.Find(CabinetDeCarte.CRANS).GetComponentsInChildren<Image>(true); int Allumes() => Crans().Count(c => c.enabled && c.color == SocleInterface.Couleur("or"));
            var bouton = Enfant(CabinetDeCarte.TEMPS); bool Montre(string icone) => bouton.Find("Icône " + icone).gameObject.activeSelf;
            Poser(horloge, "Lue", new HorlogeLue(59, new DateDuMonde(1400, 60), 0)); cabinet.Afficher();
            Assert.That(Ecrit(CabinetDeCarte.DATE), Is.EqualTo("1er mars 1400")); Assert.That(Ecrit(CabinetDeCarte.ALLURE), Is.EqualTo(CabinetDeCarte.EN_PAUSE)); Assert.That(Crans().Any(c => c.enabled), Is.False); Assert.That(Montre("vitesse") && !Montre("pause"), Is.True);
            for (int i = 0; i < HorlogeDeCarte.PALIERS.Length; i++)
            {
                Poser(horloge, "Lue", new HorlogeLue(59, new DateDuMonde(1400, 60), HorlogeDeCarte.PALIERS[i])); cabinet.Afficher();
                Assert.That(Allumes(), Is.EqualTo(i + 1)); Assert.That(Ecrit(CabinetDeCarte.ALLURE), Is.Empty); Assert.That(Montre("pause") && !Montre("vitesse"), Is.True);
            }
            Poser(horloge, "Absence", "service coupé"); cabinet.Afficher(); Assert.That(Ecrit(CabinetDeCarte.DATE), Is.EqualTo(CabinetDeCarte.DATE_ABSENTE)); Assert.That(bouton.GetComponent<Button>().interactable, Is.False);
        }

        static Rect Zone(RectTransform t) { var c = new Vector3[4]; t.GetWorldCorners(c); return Rect.MinMaxRect(c.Min(v => v.x), c.Min(v => v.y), c.Max(v => v.x), c.Max(v => v.y)); }
        // De l'écu à la dernière commande du temps, rien ne se recouvre ni ne sort du bandeau, et les plus longs nombres tiennent dans leur cellule.
        [Test] public void Rien_ne_se_chevauche_dans_le_bandeau()
        {
            Servir(); Poser(racine.GetComponent<HorlogeDeCarte>(), "Lue", new HorlogeLue(59, new DateDuMonde(1400, 60), 0)); cabinet.Afficher(); Canvas.ForceUpdateCanvases();
            var pieces = Bandeau.Find(BarreDuPays.NOM).Cast<RectTransform>().Where(t => t.name != "Filet")
                .Concat(new[] { CabinetDeCarte.PAYS, BarreDuPays.NOM_DU_PAYS, BarreDuPays.SOUS_TITRE, BoutonDeLaVille.NOM, CabinetDeCarte.DATE, CabinetDeCarte.ALLURE, "Ralentir", CabinetDeCarte.TEMPS, "Accélérer" }.Select(n => (RectTransform)Enfant(n)))
                .Concat(Bandeau.Find(CabinetDeCarte.DOSSIERS).Cast<RectTransform>()).Append((RectTransform)Bandeau.parent.Find("Menu")).ToArray();
            Assert.That(pieces.Length, Is.EqualTo(8 + 9 + 3 + 1)); Rect barre = Zone(Bandeau);
            for (int i = 0; i < pieces.Length; i++)
            {
                Rect a = Zone(pieces[i]); Assert.That(a.width > 0 && a.xMin >= barre.xMin && a.xMax <= barre.xMax && a.yMin >= barre.yMin && a.yMax <= barre.yMax, Is.True, pieces[i].name + " sort du bandeau");
                for (int j = i + 1; j < pieces.Length; j++) Assert.That(Rect.MinMaxRect(a.xMin + .1f, a.yMin + .1f, a.xMax - .1f, a.yMax - .1f).Overlaps(Zone(pieces[j])), Is.False, pieces[i].name + " recouvre " + pieces[j].name);
            }
            var longs = new Dictionary<string, string> { ["Grain"] = "12\u00A0345 t", ["Hommes"] = "20\u00A0153", ["Concorde"] = "-3", ["Renom"] = "100", ["Droit"] = "100", ["Plume"] = "999", ["Sceau"] = "999", ["Épée"] = "999" };
            foreach (var l in longs) { var t = Cellule(l.Key).Find(BarreDuPays.VALEUR).GetComponent<Text>(); t.text = l.Value; Assert.That(t.preferredWidth, Is.LessThanOrEqualTo(t.rectTransform.sizeDelta.x), l.Key + " « " + l.Value + " »"); }
            var date = Bandeau.Find(CabinetDeCarte.DATE).GetComponent<Text>();
            for (int jour = 1; jour <= 365; jour++) { date.text = TexteDuMonde.Date(new DateDuMonde(1400, jour)); Assert.That(date.preferredWidth, Is.LessThanOrEqualTo(date.rectTransform.sizeDelta.x), date.text); }
        }
    }
}
