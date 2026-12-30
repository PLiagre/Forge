using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using NUnit.Framework;

namespace Forge.Pont.Tests
{
    // `/cite` et ses devis, tels que le service les rend (`jeu/sim/tests/test_cite.py` prouve que ces réponses sont les siennes) : chaque
    // champ se lit, chaque clé qui manque est nommée, et les ordres ont la forme que le monde attend.
    public sealed class ClientCiteTests
    {
        const string DOSSIER = "Assets/ForgeLocal3D/Pont/Tests/";
        static string Cite => File.ReadAllText(DOSSIER + "cite-chambery.json"); static string Siege => File.ReadAllText(DOSSIER + "cite-chambery-siege.json");
        static Dictionary<string, object> Brute => LecteurJson.LireObjet(Cite);
        static string Devis(string nom) { var d = (Dictionary<string, object>)LecteurJson.LireObjet(File.ReadAllText(DOSSIER + "cite-chambery-devis.json"))[nom]; return Ecrire(d); }
        // Un objet déjà lu, rendu en JSON : le client ne lit que du texte.
        static string Ecrire(object v) => v == null ? "null" : v is string t ? "\"" + t.Replace("\"", "\\\"") + "\"" : v is bool b ? (b ? "true" : "false") : v is double n ? n.ToString("R", System.Globalization.CultureInfo.InvariantCulture)
            : v is List<object> l ? "[" + string.Join(",", l.Select(Ecrire)) + "]" : "{" + string.Join(",", ((Dictionary<string, object>)v).Select(p => "\"" + p.Key + "\":" + Ecrire(p.Value))) + "}";

        [Test]
        public void La_cite_servie_se_lit_en_entier()
        {
            var l = ClientCite.Relire(Cite); Assert.IsTrue(l.Presente, l.Absence); var c = l.Donnees; var brute = Brute; double N(string cle) => (double)brute[cle];
            Assert.AreEqual((N("cell_id"), N("habitants"), N("foyers"), N("tick")), ((double)c.CellId, (double)c.Habitants, (double)c.Foyers, (double)c.Tick)); Assert.AreEqual(("Chambéry", "grande-12", "grande-12"), (c.Nom, c.Maitre, c.Joueur));
            Assert.AreEqual((N("grenier_kg"), N("promis_kg"), N("bois_sur_pied_kg"), N("coupe_m2"), N("pierre_en_place_kg")), (c.GrenierKg, c.PromisKg, c.BoisSurPiedKg, c.CoupeM2, c.PierreEnPlaceKg)); Assert.AreEqual((1, 1), (c.Forteresse, c.Enceinte));
            CollectionAssert.AreEqual(new[] { "Maison de bois et de chaume", "Maison à colombages", "Maison de pierre et d'ardoise" }, c.Niveaux); CollectionAssert.AreEquivalent(new[] { "logis", "echoppe", "etable", "moulin", "four", "scierie", "forge", "tannerie", "tissage", "puits" }, c.Usages.Keys); Assert.AreEqual(("Échoppe", "Tannerie"), (c.Usages["echoppe"], c.Usages["tannerie"]));
            var brutales = ((List<object>)brute["maisons"]).Cast<Dictionary<string, object>>().ToList(); CollectionAssert.AreEqual(brutales.Select(b => (b["lot"], b["usage"], b["niveau"])), c.Maisons.Select(m => ((object)(double)m.Lot, (object)m.Usage, (object)(double)m.Niveau))); Assert.Greater(c.Maisons.Count(m => m.Usage == "forge"), 5); // les ateliers de 1400 en sont
            var maison = c.Maisons.Single(m => m.Lot == c.Chantiers[0].Lot); var brutale = brutales.Single(b => (double)b["lot"] == maison.Lot); Assert.AreEqual((1, "echoppe"), (maison.Niveau, maison.Usage)); Assert.AreEqual((brutale["etages"], brutale["foyers"], brutale["lot"]), ((object)(double)maison.Etages, (object)(double)maison.Foyers, (object)(double)maison.Lot)); Assert.Greater(maison.Etages, 0); Assert.Greater(maison.Foyers, 0); Assert.AreEqual(1, c.Date.Annee - 1399);
            var promis = c.Promis.Single(); Assert.AreEqual(ClientCite.MAISON, promis.ouvrage); Assert.AreNotEqual(maison.Lot, promis.lot); CollectionAssert.AreEqual(((List<object>)brute["effets"]).Cast<Dictionary<string, object>>().Select(e => (e["nom"], e["source"], e["grandeur"], e["grandeur_dite"], e["valeur"])), c.Effets.Select(e => ((object)e.Nom, (object)e.Source, (object)e.Grandeur, (object)e.GrandeurDite, (object)e.Valeur)));
            CollectionAssert.AreEqual(new[] { ("commerce", "echoppe", 1), ("natalite", "logis", -1) }, c.Effets.Select(e => (e.Grandeur, e.Source, Math.Sign(e.Valeur)))); // une échoppe neuve, et un logis brûlé
        }

        // Ce que le feu a pris et les puits qu'on a creusés : le site ne les montre pas.
        [Test]
        public void Une_maison_brulee_et_un_puits_creuse_se_lisent()
        {
            var c = ClientCite.Relire(Cite).Donnees; var brutes = ((List<object>)Brute["ruines"]).Cast<Dictionary<string, object>>().ToArray(); Assert.IsNotEmpty(brutes);
            CollectionAssert.AreEqual(brutes.Select(r => (r["lot"], r["usage"], r["niveau"], r["etages"], r["tick"], r["il_y_a_jours"])), c.Ruines.Select(r => ((object)(double)r.Lot, (object)r.Usage, (object)(double)r.Niveau, (object)(double)r.Etages, (object)(double)r.Tick, (object)(double)r.IlYAJours)));
            Assert.IsFalse(c.Maisons.Any(m => m.Lot == c.Ruines[0].Lot)); CollectionAssert.AreEqual(((List<object>)Brute["puits"]).Select(p => (int)(double)p), c.Puits); Assert.IsNotEmpty(c.Puits); Assert.AreEqual("Puits", c.Usages[ClientCite.PUITS]);
        }

        [Test]
        public void Le_feu_et_la_fievre_qui_viennent_d_arriver_se_lisent()
        {
            var c = ClientCite.Relire(Cite).Donnees; var brutes = ((List<object>)Brute["avis"]).Cast<Dictionary<string, object>>().ToArray(); Assert.AreEqual(3, brutes.Length);
            CollectionAssert.AreEqual(brutes.Select(a => (a["sorte"], a["nom"], a["tick"], a["il_y_a_jours"], a["nombre"], string.Join(" ", (List<object>)a["lots"]))), c.Avis.Select(a => ((object)a.Sorte, (object)a.Nom, (object)(double)a.Tick, (object)(double)a.IlYAJours, (object)(double)a.Nombre, string.Join(" ", a.Lots))));
            var inconnu = ClientCite.Relire(Cite.Replace("\"sorte\": \"feu\"", "\"sorte\": \"peste\"")); Assert.IsFalse(inconnu.Presente); StringAssert.Contains("avis", inconnu.Absence);
        }

        // Ce qu'un assaut a laissé : un pan percé, entre ses deux bouts, et une porte entamée, par son nom.
        [Test]
        public void Un_mur_perce_et_une_porte_entamee_se_lisent()
        {
            var c = ClientCite.Relire(Cite).Donnees; var brutes = ((List<object>)Brute["degats"]).Cast<Dictionary<string, object>>().ToArray(); Assert.AreEqual(2, brutes.Length);
            CollectionAssert.AreEqual(brutes.Select(d => (d["genre"], d["nom"], d["rang"], d["x_m"], d["y_m"], d["reste"], d["tick"], d["il_y_a_jours"])), c.Degats.Select(d => ((object)d.Genre, (object)d.Nom, (object)(double)d.Rang, (object)d.X, (object)d.Y, (object)d.Reste, (object)(double)d.Tick, (object)(double)d.IlYAJours)));
            var (pan, porte) = (c.Degats[0], c.Degats[1]); Assert.AreEqual((ClientCite.PAN, (string)null, 0.0), (pan.Genre, pan.Nom, pan.Reste)); CollectionAssert.AreEqual((List<object>)brutes[0]["a"], new[] { pan.A.Value.x, pan.A.Value.y }); CollectionAssert.AreEqual((List<object>)brutes[0]["b"], new[] { pan.B.Value.x, pan.B.Value.y });
            Assert.AreEqual((ClientCite.PORTE, "Porte Reine"), (porte.Genre, porte.Nom)); Assert.IsNull(porte.A); Assert.IsNull(porte.B); Assert.Greater(porte.Reste, 0);
            foreach (var (vrai, faux, dit) in new[] { ("\"genre\": \"pan\"", "\"genre\": \"fosse\"", "genre"), ("\"reste\": 0.4", "\"reste\": 1.4", "reste") }) { Assert.IsTrue(Cite.Contains(vrai), vrai); var l = ClientCite.Relire(Cite.Replace(vrai, faux)); Assert.IsFalse(l.Presente, faux); StringAssert.Contains(dit, l.Absence); }
        }

        // La même ville, qu'on assiège.
        [Test]
        public void Qui_campe_devant_les_murs_se_lit_et_personne_quand_nul_n_assiege()
        {
            const string PERSONNE = "\"siege\": null"; Assert.IsTrue(Cite.Contains(PERSONNE)); Assert.IsNull(ClientCite.Relire(Cite).Donnees.Siege); string assiegee = Cite.Replace(PERSONNE, "\"siege\": " + Siege); var s = ClientCite.Relire(assiegee).Donnees.Siege; var b = LecteurJson.LireObjet(Siege);
            Assert.AreEqual((b["maison"], (b["hommes"], b["garnison"]), b["jours"], b["camp"], b["cote"], b["battu"], b["echelles"], b["beliers"], b["machines"]), ((object)s.Maison, ((object)(double)s.Hommes, (object)(double)s.Garnison), (object)(double)s.Jours, (object)(double)s.Camp, (object)(double)s.Cote, (object)(double)s.Battu, (object)(double)s.Echelles, (object)(double)s.Beliers, (object)(double)s.Machines)); Assert.IsTrue(s.Hommes > 0 && s.Garnison > 0 && s.Echelles > 0 && s.Machines > 0);
            // Des machines qui ne battent plus rien, ou pas encore de machine.
            Assert.AreEqual(-1, ClientCite.Relire(assiegee.Replace("\"battu\": " + b["battu"], "\"battu\": null")).Donnees.Siege.Battu);
            foreach (string cle in b.Keys) { var l = ClientCite.Relire(Cite.Replace(PERSONNE, "\"siege\": " + Siege.Replace("\"" + cle + "\"", "\"autre\""))); Assert.IsFalse(l.Presente, "sans " + cle); StringAssert.Contains("siege." + cle, l.Absence); }
        }

        [Test]
        public void Un_chantier_dit_ses_etapes_ses_kilos_et_ses_bras()
        {
            var c = ClientCite.Relire(Cite).Donnees; var brutes = ((List<object>)Brute["chantiers"]).Cast<Dictionary<string, object>>().ToArray(); Assert.AreEqual(4, brutes.Length); Assert.AreEqual(4, c.Chantiers.Count);
            for (int i = 0; i < brutes.Length; i++)
            {
                var (lu, b) = (c.Chantiers[i], brutes[i]); double N(string cle) => (double)b[cle];
                Assert.AreEqual((N("identifiant"), N("journees"), N("journees_faites"), N("jours_restants"), N("bras"), N("vers")), ((double)lu.Identifiant, (double)lu.Journees, (double)lu.JourneesFaites, (double)lu.JoursRestants, (double)lu.Bras, (double)lu.Vers));
                Assert.AreEqual((N("bois_kg"), N("bois_livre_kg"), N("bois_sur_place_kg"), N("grain_restant_kg"), N("part")), (lu.BoisKg, lu.BoisLivreKg, lu.BoisSurPlaceKg, lu.GrainRestantKg, lu.Part)); Assert.AreEqual((N("pierre_kg"), N("pierre_livre_kg"), N("pierre_sur_place_kg")), (lu.PierreKg, lu.PierreLivreeKg, lu.PierreSurPlaceKg)); Assert.AreEqual((N("planches_kg"), N("planches_livre_kg"), N("planches_sur_place_kg")), (lu.PlanchesKg, lu.PlanchesLivreesKg, lu.PlanchesSurPlaceKg));
                Assert.AreEqual((b["ouvrage"], b["usage"], b["etape"], b["etape_dite"], b["travail"], b["arret"], b["maison"]), ((object)lu.Ouvrage, (object)lu.Usage, (object)lu.Etape, (object)lu.EtapeDite, (object)lu.Travail, (object)lu.Arret, (object)lu.Maison));
                var etapes = ((List<object>)b["etapes"]).Cast<Dictionary<string, object>>().ToArray(); CollectionAssert.AreEqual(new[] { "fondations", "charpente", "echafaudage", "murs", "toit" }, lu.Etapes.Select(e => e.Nom)); CollectionAssert.AreEqual(etapes.Select(e => e["monte"]), lu.Etapes.Select(e => (object)e.Monte)); CollectionAssert.AreEqual(etapes.Select(e => e["part"]), lu.Etapes.Select(e => (object)e.Part)); CollectionAssert.AreEqual(etapes.Select(e => e["dite"]), lu.Etapes.Select(e => e.Dite)); CollectionAssert.AreEqual(etapes.Select(e => e["prevue"]), lu.Etapes.Select(e => (object)e.Prevue)); Assert.AreEqual(b["amenagement"], lu.Amenagement);
            }
            // Un ouvrage n'a ni lot, ni usage, ni étages.
            Assert.AreEqual(brutes[0]["etages"], (double)c.Chantiers[0].Etages); Assert.AreEqual(c.Maisons.Single(m => m.Lot == c.Chantiers[0].Lot).Etages + 1, c.Chantiers[0].Etages); Assert.IsNull(c.Chantiers[1].Usage); Assert.AreEqual((-1, ClientCite.FORTERESSE), (c.Chantiers[1].Lot, c.Chantiers[1].Ouvrage)); Assert.Greater(c.Chantiers[1].PierreSurPlaceKg, 0);
            // Refaire le dedans d'une maison ne passe que sa première étape ; elle garde son lot, ses étages et son niveau.
            var dedans = c.Chantiers[2]; Assert.IsTrue(dedans.Amenagement); Assert.IsFalse(c.Chantiers[0].Amenagement); CollectionAssert.AreEqual(new[] { true, false, false, false, false }, dedans.Etapes.Select(e => e.Prevue)); Assert.IsTrue(c.Chantiers[0].Etapes.All(e => e.Prevue)); Assert.AreEqual((ClientCite.MAISON, "tannerie"), (dedans.Ouvrage, dedans.Usage)); Assert.GreaterOrEqual(dedans.Lot, 0);
            // La réparation des murs n'a ni lot ni usage, et ne passe qu'une étape.
            var murs = c.Chantiers[3]; Assert.AreEqual((ClientCite.REPARATION, -1, (string)null, 0), (murs.Ouvrage, murs.Lot, murs.Usage, murs.Etages)); CollectionAssert.AreEqual(new[] { true, false, false, false, false }, murs.Etapes.Select(e => e.Prevue)); Assert.Greater(murs.PierreKg, 0);
            // La halle a donné ses planches au premier chantier, et n'en avait plus pour le second.
            Assert.Greater(c.Chantiers[0].PlanchesKg, c.Chantiers[0].PlanchesLivreesKg); Assert.Greater(c.Chantiers[0].PlanchesLivreesKg, 0); Assert.AreEqual(0, c.Chantiers[1].PlanchesKg);
        }

        [Test]
        public void Les_devis_se_lisent()
        {
            DevisDeChantier Lire(string nom) { var l = ClientCite.RelireUnDevis(Devis(nom)); Assert.IsTrue(l.Presente, nom + " : " + l.Absence); return l.Donnees; }
            var d = Lire("accepte"); Assert.IsNull(d.Refus); Assert.IsTrue(d.Chiffre); Assert.AreEqual(("maison", 0, 1, "logis", "Maison de bois et de chaume"), (d.Ouvrage, d.De, d.Vers, d.Usage, d.Nom)); Assert.GreaterOrEqual(d.Lot, 0); Assert.AreEqual(d.GrainKg, d.AvanceKg); Assert.Greater(d.BoisKg, 1000); Assert.Greater(d.PierreKg, 1000);
            Assert.AreEqual((d.Journees + d.BrasParJour - 1) / d.BrasParJour, d.Jours); Assert.AreEqual("Natalité", d.Effets.Single().GrandeurDite);
            var m = Lire("ouvrage"); Assert.IsNull(m.Usage); Assert.AreEqual((ClientCite.ENCEINTE, -1), (m.Ouvrage, m.Lot)); Assert.Less(m.AvanceKg, m.GrainKg); Assert.AreEqual(2, m.Effets.Count);
            var murs = Lire("reparation"); Assert.AreEqual((ClientCite.REPARER, ClientCite.REPARATION, -1, (string)null, (string)null), (murs.Geste, murs.Ouvrage, murs.Lot, murs.Usage, murs.Refus)); Assert.Greater(murs.PierreKg, murs.BoisKg); Assert.Greater(murs.BoisKg, 0); Assert.IsEmpty(murs.Effets); Assert.IsNull(murs.Endroit);
            var g = Lire("sans_grain"); Assert.IsTrue(g.Chiffre); StringAssert.StartsWith("grenier insuffisant", g.Refus); Assert.AreEqual(d.Journees, g.Journees);
            var p = Lire("sans_place"); Assert.IsFalse(p.Chiffre); Assert.AreEqual("un chantier y est déjà ouvert", p.Refus); Assert.AreEqual(0, p.Journees);
            var r = Lire("amenagement"); Assert.AreEqual((ClientCite.BATIR, ClientCite.AMELIORER, ClientCite.AMENAGER, ClientCite.AMELIORER), (d.Geste, m.Geste, r.Geste, p.Geste)); Assert.AreEqual((r.De, "four"), (r.Vers, r.Usage)); Assert.Less(r.GrainKg, d.GrainKg); // ni son niveau, ni son toit ne changent
            // Un atelier dit ce qu'il ferait à cette place ; une autre maison n'en dit rien.
            foreach (var sans in new[] { d, m, g }) Assert.IsNull(sans.Atelier, sans.Nom); var a = Lire("atelier").Atelier; var brut = (Dictionary<string, object>)LecteurJson.LireObjet(Devis("atelier"))["atelier"]; double N(string cle) => (double)brut[cle];
            Assert.AreEqual(("outils", "Outils", brut["dans_les_murs"]), (a.Produit, a.ProduitDit, (object)a.DansLesMurs)); Assert.AreEqual((N("foyers"), N("bras"), N("kg_par_jour")), ((double)a.Foyers, (double)a.Bras, a.KgParJour)); Assert.Greater(a.KgParJour, 0.1);
            Assert.AreEqual((N("halle_m"), N("porte_m"), N("riviere_m")), (a.HalleM, a.PorteM, a.RiviereM)); Assert.AreEqual((N("part_en_chemin"), N("part_a_la_matiere"), N("part_a_la_halle"), N("part_a_l_eau"), N("part_a_l_etabli")), (a.EnChemin, a.ALaMatiere, a.ALaHalle, a.ALEau, a.ALEtabli)); Assert.AreEqual(1, a.EnChemin + a.ALaMatiere + a.ALaHalle + a.ALEau + a.ALEtabli, 1e-4); Assert.AreEqual(0, a.ALEau, "une forge ne porte pas d'eau");
            // Ce que la ville en tirerait : tout, d'une forge quand les outils manquent ; rien, d'un four quand c'est la farine qui manque.
            foreach (string nom in new[] { "atelier", "amenagement" })
            {
                var o = (Dictionary<string, object>)LecteurJson.LireObjet(Devis(nom))["atelier"]; var q = Lire(nom).Atelier; Assert.AreEqual((o["manque_kg_par_jour"], o["utile_kg_par_jour"], o["frein"]), ((object)q.ManqueKgParJour, (object)q.UtileKgParJour, (object)q.Frein));
                CollectionAssert.AreEqual(((List<object>)o["matieres"]).Cast<Dictionary<string, object>>().Select(x => (x["matiere"], x["nom"], x["dit"], x["kg_par_jour"], x["reste_kg_par_jour"] ?? -1.0)), q.Matieres.Select(x => ((object)x.Matiere, (object)x.Nom, (object)x.Dit, (object)x.KgParJour, (object)x.ResteKgParJour))); Assert.AreEqual(2, q.Matieres.Count);
            }
            Assert.AreEqual(a.KgParJour, a.UtileKgParJour); Assert.IsNull(a.Frein); Assert.IsTrue(a.Matieres.Any(x => x.ResteKgParJour < 0)); var four = r.Atelier; Assert.AreEqual((0.0, "farine"), (four.UtileKgParJour, four.Frein)); Assert.Greater(four.ManqueKgParJour, four.KgParJour);
        }

        // Ce que vaut la place : l'eau qu'on y boirait, les mots des cinq questions, les points d'eau que le chantier change, et la ville entière.
        [Test]
        public void L_endroit_d_un_devis_se_lit()
        {
            Dictionary<string, object> O(object v) => (Dictionary<string, object>)v; IEnumerable<Dictionary<string, object>> Liste(object v) => ((List<object>)v).Cast<Dictionary<string, object>>(); string Lots(IEnumerable<double> v) => string.Join(" ", v);
            EndroitLu Lire(string nom) { var l = ClientCite.RelireUnDevis(Devis(nom)); Assert.IsTrue(l.Presente, nom + " : " + l.Absence); return l.Donnees.Endroit; }
            Assert.IsNull(Lire("ouvrage"), "un ouvrage ne loge personne"); Assert.IsNull(Lire("sans_place"));
            foreach (string nom in new[] { "accepte", "amenagement", "atelier", "salissant", "puits", "ruine", "sans_grain" })
            {
                var b = O(LecteurJson.LireObjet(Devis(nom))["endroit"]); var e = Lire(nom); Assert.AreEqual(b["ans"], (double)e.Ans, nom);
                foreach (var (cle, lu) in new[] { ("avant", e.Avant), ("apres", e.Apres) }) { var a = O(b[cle]); Assert.AreEqual((a["fievres"], a["incendies"], a["maisons"], a["morts"]), ((object)lu.Fievres, (object)lu.Incendies, (object)lu.Maisons, (object)lu.Morts), nom + " " + cle); }
                if (b["eau"] == null) Assert.IsNull(e.Eau, nom); else { var x = O(b["eau"]); Assert.AreEqual((x["nom"], x["sorte"], x["m"]), ((object)e.Eau.Nom, (object)e.Eau.Sorte, (object)e.Eau.M), nom); }
                CollectionAssert.AreEqual(Liste(b["vues"]).Select(v => (v["vue"], v["nom"], v["mot"], v["valeur"], v["classe"], v["classe_avant"] ?? -1.0)), e.Vues.Select(v => ((object)v.Vue, (object)v.Nom, (object)v.Mot, (object)v.Valeur, (object)(double)v.Classe, (object)(double)v.ClasseAvant)), nom);
                CollectionAssert.AreEqual(Liste(b["points"]).Select(p => (p["nom"], p["sorte"], p["mot"], p["lot"] ?? -1.0, p["classe"], p["habitants"], p["habitants_avant"] ?? -1.0, p["souillure"], p["souillure_avant"] ?? -1.0, string.Join(" ; ", Liste(p["souillent"]).Select(s => s["usage"] + " " + s["nom"] + " " + s["part"] + " " + Lots(((List<object>)s["lots"]).Cast<double>()))))),
                    e.Points.Select(p => ((object)p.Nom, (object)p.Sorte, (object)p.Mot, (object)(double)p.Lot, (object)(double)p.Classe, (object)(double)p.Habitants, (object)(double)p.HabitantsAvant, (object)p.Souillure, (object)p.SouillureAvant, string.Join(" ; ", p.Souillent.Select(s => s.Usage + " " + s.Nom + " " + s.Part + " " + Lots(s.Lots.Select(x => (double)x)))))), nom);
            }
            // Un lot nu n'a pas de mot aujourd'hui, une maison qu'on aménage en a un ; un puits ne loge personne, mais on y boira.
            Assert.IsTrue(Lire("accepte").Vues.Count == 5 && Lire("accepte").Vues.All(v => v.ClasseAvant < 0)); Assert.IsTrue(Lire("amenagement").Vues.All(v => v.ClasseAvant >= 0) && Lire("amenagement").Vues.Any(v => v.Classe > v.ClasseAvant)); var puits = Lire("puits"); Assert.IsNull(puits.Eau); Assert.IsEmpty(puits.Vues);
            var neuf = puits.Points.Single(p => p.SouillureAvant < 0); Assert.AreEqual((ClientCite.PUITS, LecteurJson.LireObjet(Devis("puits"))["lot"], -1L), (neuf.Sorte, (object)(double)neuf.Lot, neuf.HabitantsAvant)); Assert.Greater(neuf.Habitants, 0); Assert.Less(puits.Apres.Morts, puits.Avant.Morts); Assert.IsTrue(Lire("salissant").Points.Any(p => p.Souillure > p.SouillureAvant && p.SouillureAvant >= 0)); Assert.IsEmpty(Lire("accepte").Points, "un logis ne salit aucun puits à vue");
        }

        [Test]
        public void Une_cle_qui_manque_ou_se_trompe_refuse_la_reponse_en_la_nommant()
        {
            foreach (string cle in new[] { "siege", "degats", "genre", "rang", "reste", "x_m", "y_m", "maitre", "maison_du_joueur", "habitants", "forteresse", "enceinte", "tick", "date", "grenier_kg", "promis_kg", "bois_sur_pied_kg", "coupe_m2", "pierre_en_place_kg", "niveaux", "usages", "maisons", "chantiers", "promis", "effets", "etages", "monte", "bras", "arret", "jours_restants", "pierre_sur_place_kg", "planches_kg", "planches_livre_kg", "planches_sur_place_kg", "grandeur_dite", "amenagement", "prevue", "ruines", "puits", "il_y_a_jours" })
            {
                Assert.IsTrue(Cite.Contains("\"" + cle + "\""), cle + " n'est pas dans la réponse : rien n'est prouvé"); var l = ClientCite.Relire(Cite.Replace("\"" + cle + "\"", "\"autre\"")); Assert.IsFalse(l.Presente, "sans " + cle); StringAssert.Contains(cle, l.Absence);
            }
            foreach (var (vrai, faux, dit) in new[] { ("\"monte\": 0.0", "\"monte\": 1.5", "monte"), ("\"part\": 0.0", "\"part\": -0.1", "part"), ("\"grenier_kg\": ", "\"grenier_kg\": -", "grenier_kg"), ("\"niveau\": 1", "\"niveau\": 0", "niveau"), ("\"usage\": \"echoppe\"", "\"usage\": 3", "usage"), ("\"bras\": 120", "\"bras\": \"cent\"", "bras") })
            {
                Assert.IsTrue(Cite.Contains(vrai), vrai); var l = ClientCite.Relire(Cite.Replace(vrai, faux)); Assert.IsFalse(l.Presente, faux); StringAssert.Contains(dit, l.Absence);
            }
            foreach (string cle in new[] { "grain_kg", "avance_kg", "bois_kg", "planches_kg", "atelier", "endroit", "ans", "avant", "apres", "morts", "eau", "m", "vues", "classe", "classe_avant", "points", "souillure_avant", "habitants_avant", "souillent", "pierre_kg", "jours", "bras_par_jour", "nom", "dit", "vers", "de", "effets", "refus", "geste" }) { string sans = Devis("salissant").Replace("\"" + cle + "\":", "\"autre\":"); Assert.AreNotEqual(Devis("salissant"), sans, cle); var l = ClientCite.RelireUnDevis(sans); Assert.IsFalse(l.Presente, "sans " + cle); StringAssert.Contains(cle, l.Absence); }
            foreach (string cle in new[] { "produit", "produit_dit", "foyers", "bras", "kg_par_jour", "part_en_chemin", "part_a_la_matiere", "part_a_la_halle", "part_a_l_eau", "part_a_l_etabli", "halle_m", "porte_m", "riviere_m", "dans_les_murs", "manque_kg_par_jour", "utile_kg_par_jour", "frein", "matieres", "matiere", "reste_kg_par_jour" }) { string sans = Devis("atelier").Replace("\"" + cle + "\":", "\"autre\":"); Assert.AreNotEqual(Devis("atelier"), sans, cle); var l = ClientCite.RelireUnDevis(sans); Assert.IsFalse(l.Presente, "sans " + cle); StringAssert.Contains("atelier.", l.Absence); StringAssert.Contains(cle, l.Absence); }
            // Ce qui retient un atelier est l'une de ses matières, ou la halle pleine ; un chantier passe au moins une étape.
            StringAssert.Contains("atelier.frein", ClientCite.RelireUnDevis(Devis("amenagement").Replace("\"frein\":\"farine\"", "\"frein\":\"laine\"")).Absence); Assert.IsTrue(ClientCite.RelireUnDevis(Devis("amenagement").Replace("\"frein\":\"farine\"", "\"frein\":\"halle_pleine\"")).Presente); StringAssert.Contains("étape prévue", ClientCite.Relire(Cite.Replace("\"prevue\": true", "\"prevue\": false")).Absence);
            // Un devis sans chiffres n'existe que s'il est refusé ; un reste de soustraction n'est pas une dette.
            StringAssert.Contains("journees", ClientCite.RelireUnDevis(Devis("sans_place").Replace("\"un chantier y est déjà ouvert\"", "null")).Absence); Assert.AreEqual(0, ClientCite.Relire(Cite.Replace("\"promis_kg\": ", "\"promis_kg\": -0.0000001, \"avant\": ")).Donnees.PromisKg);
        }

        [Test]
        public void Les_ordres_ont_la_forme_que_le_monde_attend()
        {
            void Egal(string ecrit, params (string cle, object valeur)[] voulus) { var o = LecteurJson.LireObjet(ecrit); CollectionAssert.AreEquivalent(voulus.Select(v => v.cle), o.Keys); foreach (var (cle, valeur) in voulus) Assert.AreEqual(valeur, o[cle], cle); }
            Egal(ClientCite.Batir("grande-12", 10433, 604, "logis"), ("type", "batir_sur_un_lot"), ("maison", "grande-12"), ("cell", 10433.0), ("lot", 604.0), ("usage", "logis"));
            Egal(ClientCite.Ameliorer("grande-12", 10433, 604), ("type", "ameliorer_une_maison"), ("maison", "grande-12"), ("cell", 10433.0), ("lot", 604.0));
            Egal(ClientCite.Amenager("grande-12", 10433, 604, "four"), ("type", "amenager_une_maison"), ("maison", "grande-12"), ("cell", 10433.0), ("lot", 604.0), ("usage", "four"));
            Egal(ClientCite.Agrandir("maison \"à part\"", 10433, ClientCite.ENCEINTE), ("type", "agrandir_la_ville"), ("maison", "maison \"à part\""), ("cell", 10433.0), ("ouvrage", "enceinte"));
            Egal(ClientCite.Reparer("grande-12", 10433), ("type", "reparer_les_murs"), ("maison", "grande-12"), ("cell", 10433.0));
        }
    }
}
