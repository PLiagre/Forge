using System.Collections.Generic;
using System.IO;
using System.Linq;
using NUnit.Framework;

namespace Forge.Pont.Tests
{
    // Les batailles et les sièges tels que `/guerres`, `/guerres/ordres` et `/horloge` les rendent. Les réponses figées sont celles du service, à graine 0, pour la Savoie : une rencontre
    // en rase campagne, un siège mené devant Lyon, l'assaut qu'on y donne, celui que Chambéry subit. Chaque clé qui manque est nommée.
    public sealed class EngagementsLusTests
    {
        const string SAVOIE = "grande-12", FRANCE = "grande-3", LYON = "plausible-10424-0"; const long CHAMBERY = 10433, LYON_CELLULE = 10424;
        static Dictionary<string, object> figees;
        static Dictionary<string, object> O(object v) => (Dictionary<string, object>)v;
        static List<object> L(object v) => (List<object>)v;
        // Une partie de ce que le service rendait à ce moment : `guerres`, `ordres`, `horloge`, `chefs`, `alertes`, `devis`.
        public static object Brut(string moment, string partie) => O((figees ??= LecteurJson.LireObjet(File.ReadAllText("Assets/ForgeLocal3D/Pont/Tests/batailles-savoie.json")))[moment])[partie];
        public static AffairesDeGuerre Guerres(string moment) { var lu = ClientAffaires.Relire(ClientProvinceTests.Ecrire(Brut(moment, "guerres"))); Assert.IsTrue(lu.Presente, lu.Absence); return lu.Donnees; }
        public static OrdresDeGuerre Ordres(string moment) { var lu = ClientGuerre.RelireOrdres(ClientProvinceTests.Ecrire(Brut(moment, "ordres")), SAVOIE); Assert.IsTrue(lu.Presente, lu.Absence); return lu.Donnees; }
        static HorlogeLue Horloge(string moment) { var lu = ClientHorloge.Relire(ClientProvinceTests.Ecrire(Brut(moment, "horloge"))); Assert.IsTrue(lu.Presente, lu.Absence); return lu.Donnees; }
        static long Somme(BilanDeCamp b) => b.Morts + b.Blesses + b.Fuyards + b.Restent;

        [Test] public void Une_bataille_se_lit_de_la_rencontre_a_son_issue()
        {
            var b = Guerres("rase_campagne").Batailles.Single(); Assert.AreEqual((EngagementLu.RENCONTRE, true, CHAMBERY, 1400L), (b.Etat, b.Retient, b.CellId, b.Date.Annee)); Assert.IsNull(b.RefusDeSeDerober, "le joueur peut s'y dérober"); Assert.IsNull(b.Assaut, "rase campagne"); Assert.IsNull(b.Issue); Assert.AreEqual(EngagementLu.PERSONNE, b.Derobade); Assert.IsTrue(b.Point.X > 0 && b.Point.Y > 0);
            var mien = b.CampDe(SAVOIE); var autre = b.Contre(mien); Assert.AreEqual((0, 1500L, 915L, 525L, 60L, true), (mien.Numero, mien.Hommes, mien.Pietons, mien.Tireurs, mien.Cavaliers, mien.Assaillant)); Assert.AreEqual((1, 1400L, FRANCE, false), (autre.Numero, autre.Hommes, autre.Maison, autre.Assaillant)); Assert.AreSame(mien, b.Contre(autre)); Assert.IsNull(b.CampDe("personne")); Assert.IsNull(b.CampDe(null));
            Assert.AreEqual((7d, 5d), (mien.Chef.Guerre, autre.Chef.Guerre)); Assert.AreEqual(("personne-grande-12", "Amédée VIII de Savoie", false, (string)null), (mien.Chef.Personne, mien.Chef.Nom, mien.Chef.Present, mien.Chef.Sort), "il commande de Chambéry, sans être sur le champ"); Assert.AreEqual((CampDeBataille.JOUEUR, CampDeBataille.CAPITAINE), (mien.Commande, autre.Commande)); foreach (var c in b.Camps) { Assert.AreEqual(c.Hommes, c.Pietons + c.Tireurs + c.Cavaliers); Assert.IsNull(c.Bilan); Assert.IsNotEmpty(c.Armees); }
            // La même, livrée par le capitaine : elle ne retient plus rien, elle reste celle de la Savoie, et chaque camp retrouve tous ses hommes dans son bilan.
            var finie = Guerres("gagnee").Batailles.Single(); Assert.AreEqual((b.Identifiant, EngagementLu.FINIE, false), (finie.Identifiant, finie.Etat, finie.Retient)); Assert.AreEqual((0, IssueDeBataille.REPLI), (finie.Issue.Vainqueur, finie.Issue.Regle)); Assert.AreEqual(CampDeBataille.CAPITAINE, finie.CampDe(SAVOIE).Commande); foreach (var c in finie.Camps) Assert.AreEqual(c.Hommes, Somme(c.Bilan)); Assert.IsFalse(finie.PlacePrise);
            var perdue = Guerres("perdue").Batailles.Single(); Assert.AreEqual((1, 0), (perdue.CampDe(SAVOIE).Numero, perdue.Issue.Vainqueur));
        }

        // Le chef sur le champ en personne, et ce que la bataille lui a fait ; une maison sans chef envoie ses hommes sous un capitaine que le monde ne nomme pas.
        [Test] public void Un_camp_dit_le_sort_de_son_chef()
        {
            ChefDeCamp Chef(string moment, System.Action<Dictionary<string, object>> changer) { var g = O(LecteurJson.LireObjet(ClientProvinceTests.Ecrire(Brut(moment, "guerres")))); changer(O(O(L(O(L(g["batailles"])[0])["camps"])[0])["chef"])); var lu = ClientAffaires.Relire(ClientProvinceTests.Ecrire(g)); Assert.IsTrue(lu.Presente, lu.Absence); return lu.Donnees.Batailles[0].Camps[0].Chef; }
            var present = Chef("rase_campagne", c => c["presence"] = true); Assert.AreEqual((true, (string)null), (present.Present, present.Sort)); foreach (string sort in new[] { ChefDeCamp.TUE, ChefDeCamp.BLESSE }) Assert.AreEqual(sort, Chef("gagnee", c => c["sort"] = sort).Sort);
            Assert.AreEqual("Guilhem, seigneur de Lyon", Guerres("place").Batailles.Single().Camps.Single(c => c.Maison == LYON).Chef.Nom); var sans = Chef("rase_campagne", c => c["personnage"] = c["nom"] = null); Assert.AreEqual(((string)null, (string)null, 7d), (sans.Personne, sans.Nom, sans.Guerre));
        }

        [Test] public void Un_assaut_dit_les_moyens_de_l_assaillant_et_ce_qu_il_coute_a_la_place()
        {
            var b = Guerres("place").Batailles.Single(); Assert.AreEqual((true, 175L, 1L, 2L, 1L), (b.Assaut.Muree, b.Assaut.Echelles, b.Assaut.Beliers, b.Assaut.Machines, b.Assaut.Breches)); Assert.IsNull(b.Assaut.Dommages); Assert.IsFalse(b.PlacePrise, "l'assaut n'est pas fini");
            var prise = Guerres("prise").Batailles.Single(); Assert.IsTrue(prise.PlacePrise); Assert.Greater(prise.Assaut.Dommages.SacKg, 700000); Assert.AreEqual(prise.Assaut.Dommages.SacKg, prise.VivresKg);
            var tenue = Guerres("repoussee").Batailles.Single(); Assert.IsFalse(tenue.PlacePrise); Assert.AreEqual(0, tenue.Assaut.Dommages.SacKg); Assert.AreEqual(1, tenue.Issue.Vainqueur);
            var defense = Guerres("defense").Batailles.Single(); Assert.AreEqual((SAVOIE, 1), (defense.Camps[1].Maison, defense.CampDe(SAVOIE).Numero)); StringAssert.Contains("leur ville", defense.RefusDeSeDerober); var perte = Guerres("perte").Batailles.Single(); Assert.IsTrue(perte.PlacePrise); Assert.AreEqual(3L, perte.Assaut.Dommages.Brulees);
        }

        [Test] public void Un_siege_dit_sa_garnison_ses_murs_et_ses_travaux()
        {
            var s = Guerres("travaux").Sieges.Single(x => x.CellId == LYON_CELLULE); Assert.AreEqual((SAVOIE, LYON, true, 2355L, 0L, 2240L), (s.Assiegeant, s.Defenseur, s.Muree, s.MursM, s.Breches, s.Garnison)); Assert.Less(s.Debut, 0, "il s'est ouvert avant le premier jour");
            Assert.AreEqual((200L, 2L, 2L, TravauxDuSiege.MACHINE, 200L, 5L), (s.Travaux.Echelles, s.Travaux.Beliers, s.Travaux.Machines, s.Travaux.Ouvrage, s.Travaux.Bras, s.Travaux.JoursRestants)); Assert.IsNull(s.Travaux.DernierAssaut);
            var apres = Guerres("repoussee").Sieges.Single(x => x.CellId == LYON_CELLULE); Assert.IsNull(apres.Travaux.Ouvrage, "tout est bâti"); Assert.AreEqual((2L, 0L), (apres.Travaux.DernierAssaut.Value, apres.Travaux.JoursRestants)); Assert.Less(apres.Travaux.Echelles, s.Travaux.Echelles, "l'assaut a cassé des échelles");
            var subi = Guerres("assiegee").Sieges.Single(x => x.CellId == CHAMBERY); Assert.AreEqual((FRANCE, SAVOIE, 2L), (subi.Assiegeant, subi.Defenseur, subi.Breches)); Assert.IsFalse(Guerres("prise").Sieges.Any(x => x.CellId == LYON_CELLULE), "la place prise n'est plus assiégée");
        }

        [Test] public void Une_armee_qui_assiege_dit_ce_que_vaudrait_son_assaut()
        {
            var a = Ordres("travaux").Armees.Single(x => x.Siege == LYON_CELLULE); Assert.IsNull(a.Assaut.Refus); Assert.AreEqual((AvisDuCapitaine.INCERTAIN, "incertain", 4000L, 2240L, true), (a.Assaut.Avis.Cle, a.Assaut.Avis.Mot, a.Assaut.Avis.Hommes, a.Assaut.Avis.Garnison, a.Assaut.Avis.Pret)); Assert.AreEqual(1.23, a.Assaut.Avis.Rapport.Value, .01); Assert.IsNull(a.Ordre);
            Assert.AreEqual((AvisDuCapitaine.SUR, "gagné d'avance"), (Ordres("siege").Armees.Single().Assaut.Avis.Cle, Ordres("siege").Armees.Single().Assaut.Avis.Mot));
            var ordonnee = Ordres("ordre_d_assaut").Armees.Single(); Assert.AreEqual(OrdreDuJour.DONNER_L_ASSAUT, ordonnee.Ordre.Type); Assert.IsNull(ordonnee.Ordre.Destination);
            StringAssert.Contains("se relèvent du dernier assaut", Ordres("repoussee").Armees.Single().Assaut.Refus); var libre = Ordres("gagnee").Armees.Single(); Assert.IsNull(libre.Assaut.Avis, "elle n'assiège rien"); StringAssert.Contains("n'assiège aucune place", libre.Assaut.Refus);
        }

        [Test] public void L_horloge_dit_la_bataille_qui_arrete_le_monde()
        {
            foreach (string moment in new[] { "rase_campagne", "attaquee", "place", "defense" }) Assert.AreEqual(Guerres(moment).Batailles.Single(b => b.Retient).Identifiant, Horloge(moment).Bataille, moment);
            foreach (string moment in new[] { "gagnee", "perdue", "travaux", "prise", "relevee", "perte" }) Assert.IsNull(Horloge(moment).Bataille, moment);
        }

        // Les alertes d'un siège ouvert avant le premier jour du monde portent un jour négatif ; elles se lisent comme les autres, et chaque bataille y dit son numéro.
        [Test] public void Les_alertes_disent_le_siege_et_la_bataille()
        {
            AlertesLues Alertes(string moment) { var lu = ClientAlertes.Relire(ClientProvinceTests.Ecrire(Brut(moment, "alertes")), SAVOIE); Assert.IsTrue(lu.Presente, moment + " : " + lu.Absence); return lu.Donnees; }
            CasDAlerte Cas(string moment, string sorte) => Alertes(moment).Alertes.Single(a => a.Sorte == sorte).Cas.Single(); var siege = Cas("assiegee", "siege"); Assert.AreEqual((CHAMBERY, -29L), (siege.CellId.Value, siege.Depuis.Value));
            foreach (var (moment, sorte) in new[] { ("rase_campagne", "bataille"), ("attaquee", "bataille"), ("place", "bataille"), ("defense", "bataille"), ("gagnee", "victoire"), ("prise", "victoire"), ("perdue", "defaite"), ("repoussee", "defaite"), ("perte", "defaite") }) Assert.AreEqual(Guerres(moment).Batailles.Single().Identifiant, Cas(moment, sorte).Bataille, moment);
        }

        // Tant qu'un camp se dérobe, l'autre reste maître du terrain sans combat : ni issue, ni bilan.
        [Test] public void Une_rencontre_derobee_se_lit_sans_issue()
        {
            var guerres = O(LecteurJson.LireObjet(ClientProvinceTests.Ecrire(Brut("rase_campagne", "guerres")))); var b = O(L(guerres["batailles"])[0]); b["etat"] = "derobee"; b["retient"] = false; b["derobade"] = 0d; b.Remove("se_derober");
            var lu = ClientAffaires.Relire(ClientProvinceTests.Ecrire(guerres)); Assert.IsTrue(lu.Presente, lu.Absence); var d = lu.Donnees.Batailles[0]; Assert.AreEqual((EngagementLu.DEROBEE, 0, false), (d.Etat, d.Derobade, d.Retient)); Assert.IsNull(d.Issue); Assert.IsNull(d.Camps[0].Bilan);
        }

        [Test] public void Une_cle_absente_ou_fausse_refuse_la_reponse_en_la_nommant()
        {
            int essais = 0; string gagnee = ClientProvinceTests.Ecrire(Brut("gagnee", "guerres")), rencontre = ClientProvinceTests.Ecrire(Brut("place", "guerres")), prise = ClientProvinceTests.Ecrire(Brut("prise", "guerres")), ordres = ClientProvinceTests.Ecrire(Brut("travaux", "ordres"));
            Dictionary<string, object> Sous(Dictionary<string, object> o, string[] pas) { foreach (string p in pas) o = O(int.TryParse(p, out int i) ? L(o["_"])[i] : o[p] is List<object> l ? new Dictionary<string, object> { ["_"] = l } : o[p]); return o; }
            void Refuse(string json, string ou, string cle, object valeur, bool retirer = true)
            {
                var r = LecteurJson.LireObjet(json); var o = Sous(r, ou == "" ? new string[0] : ou.Split('.')); Assert.IsTrue(o.ContainsKey(cle), ou + "." + cle + " n'est pas servie"); if (retirer) o.Remove(cle); else o[cle] = valeur; string neuf = ClientProvinceTests.Ecrire(r), absence;
                if (json == ordres) { var lu = ClientGuerre.RelireOrdres(neuf, SAVOIE); Assert.IsFalse(lu.Presente, ou + "." + cle + " passe sans refus"); absence = lu.Absence; } else { var lu = ClientAffaires.Relire(neuf); Assert.IsFalse(lu.Presente, ou + "." + cle + " passe sans refus"); absence = lu.Absence; }
                StringAssert.Contains(cle, absence); essais++;
            }
            Refuse(gagnee, "", "batailles", null); foreach (string cle in new[] { "identifiant", "tick", "cell_id", "rang", "guerre", "date", "etat", "retient", "camps", "derobade", "issue", "vivres_kg", "point" }) Refuse(gagnee, "batailles.0", cle, null);
            foreach (string cle in new[] { "camp", "role", "maison", "commande", "armees", "chef", "hommes", "pietons", "tireurs", "cavaliers", "bilan" }) Refuse(gagnee, "batailles.0.camps.1", cle, null); foreach (string cle in new[] { "personnage", "nom", "guerre", "presence", "sort" }) Refuse(gagnee, "batailles.0.camps.0.chef", cle, null); Refuse(gagnee, "batailles.0.camps.0.chef", "sort", "pris", false); foreach (string cle in new[] { "morts", "blesses", "fuyards", "restent" }) Refuse(gagnee, "batailles.0.camps.0.bilan", cle, null);
            foreach (string cle in new[] { "vainqueur", "regle", "pas" }) Refuse(gagnee, "batailles.0.issue", cle, null); Refuse(rencontre, "batailles.0", "se_derober", null); Refuse(rencontre, "batailles.0.se_derober", "refus", null);
            foreach (string cle in new[] { "muree", "echelles", "beliers", "machines", "breches", "dommages" }) Refuse(prise, "batailles.0.assaut", cle, null); foreach (string cle in new[] { "pans", "portes", "brulees", "sac_kg" }) Refuse(prise, "batailles.0.assaut.dommages", cle, null);
            foreach (string cle in new[] { "garnison", "muree", "murs_m", "breches", "travaux" }) Refuse(rencontre, "sieges.0", cle, null); foreach (string cle in new[] { "echelles", "beliers", "machines", "bras", "jours_restants", "ouvrage", "dernier_assaut" }) Refuse(rencontre, "sieges.0.travaux", cle, null);
            foreach (string cle in new[] { "assaut", "meneur", "mener", "rentrer" }) Refuse(ordres, "armees.0", cle, null); foreach (string cle in new[] { "refus", "avis" }) Refuse(ordres, "armees.0.assaut", cle, null); foreach (string cle in new[] { "cle", "mot", "rapport", "hommes", "garnison", "pret" }) Refuse(ordres, "armees.0.assaut.avis", cle, null);
            // Un état, un rôle ou une issue que le contrat ne connaît pas, un camp hors des deux, une bataille finie sans issue.
            Refuse(gagnee, "batailles.0", "etat", "suspendue", false); Refuse(gagnee, "batailles.0.camps.0", "role", "arbitre", false); Refuse(gagnee, "batailles.0.issue", "regle", "nulle", false); Refuse(gagnee, "batailles.0.issue", "vainqueur", 2d, false); Refuse(gagnee, "batailles.0", "issue", null, false); Refuse(gagnee, "batailles.0.camps.0", "camp", 1d, false); Refuse(rencontre, "sieges.0.travaux", "ouvrage", "tour", false);
            Assert.GreaterOrEqual(essais, 60);
        }
    }
}
