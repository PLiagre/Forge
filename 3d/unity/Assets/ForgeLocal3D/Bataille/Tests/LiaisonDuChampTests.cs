using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading;
using Forge.Pont;
using NUnit.Framework;
using UnityEngine;

namespace Forge.Bataille.Tests
{
    // Le fil entre le champ et le monde : les gestes partent dans l'ordre, un refus se dit en clair, et une troupe qui n'écoute plus ne retient pas les autres.
    public sealed class LiaisonDuChampTests
    {
        const string EN_DEROUTE = "cette troupe est en déroute : elle n'écoute plus";
        static OrdreDeTroupe Tenir(int troupe) => new OrdreDeTroupe { Troupe = troupe, Ordre = OrdreDeTroupe.TENIR };
        static List<ReponseDuMonde> Attendre(LiaisonDuChamp l) { var sortie = new List<ReponseDuMonde>(); for (int k = 0; k < 2000 && l.EnVol; k++) { sortie.AddRange(l.Ramasser()); Thread.Sleep(1); } Assert.IsFalse(l.EnVol, "le monde n'a pas répondu"); return sortie; }

        // Un monde qui prend tout l'envoi ou rien, comme le vrai, et dont une troupe fuit.
        sealed class FauxMonde
        {
            public readonly List<string> Recus = new List<string>(); public int Sourde = -1; public Exception Panne;
            public RecuIntention Deposer(string json)
            {
                lock (Recus) Recus.Add(json); if (Panne != null) throw Panne; var o = LecteurJson.LireObjet(json); if (!(o.TryGetValue("ordres", out var v) && v is List<object> ordres)) return RecuIntention.AccepteeAu(12);
                for (int k = 0; k < ordres.Count; k++) if ((double)((Dictionary<string, object>)ordres[k])["troupe"] == Sourde) return RecuIntention.Refusee(400, "ordre " + (k + 1) + " : " + EN_DEROUTE); return RecuIntention.AccepteeAu(12);
            }
        }

        [Test] public void Les_gestes_partent_dans_l_ordre_ou_ils_sont_faits()
        {
            var monde = new FauxMonde(); int fermee = 0; using (var l = new LiaisonDuChamp("grande-12", 7, json => { Thread.Sleep(3); return monde.Deposer(json); }, () => fermee++))
            {
                for (int k = 0; k < 6; k++) l.Ordonner(new[] { Tenir(k) }, "g" + k); l.Confier(true, "confier"); l.Ordonner(new OrdreDeTroupe[0], "rien"); var r = Attendre(l); CollectionAssert.AreEqual(new[] { "g0", "g1", "g2", "g3", "g4", "g5", "confier" }, r.Select(x => x.Quoi)); Assert.IsTrue(r.All(x => x.Refus == null)); Assert.AreEqual(7, monde.Recus.Count);
                for (int k = 0; k < 6; k++) StringAssert.Contains("\"troupe\":" + k + ",", monde.Recus[k]); var dernier = LecteurJson.LireObjet(monde.Recus[6]); Assert.AreEqual(("confier_bataille", "grande-12", 7d, true), ((string)dernier["type"], (string)dernier["maison"], (double)dernier["bataille"], (bool)dernier["confiee"]));
            }
            Assert.AreEqual(1, fermee);
        }

        [Test] public void Une_troupe_en_fuite_n_arrete_pas_les_ordres_des_autres()
        {
            var monde = new FauxMonde { Sourde = 2 }; var l = new LiaisonDuChamp("grande-12", 7, monde.Deposer); var ordres = Enumerable.Range(0, 4).Select(Tenir).ToList(); l.Ordonner(ordres, "Halte"); var r = Attendre(l).Single(); Assert.IsNull(r.Refus, "trois troupes ont obéi"); CollectionAssert.AreEqual(new[] { ordres[0], ordres[1], ordres[3] }, r.Ordres); CollectionAssert.AreEqual(ordres, r.Demandes); Assert.AreEqual(5, monde.Recus.Count, "ensemble, puis une à une");
            // Seule, elle dit pourquoi elle n'écoute pas, sans le rang que le monde donne aux ordres d'un envoi.
            l.Ordonner(new[] { ordres[2] }, "Halte"); r = Attendre(l).Single(); Assert.AreEqual(EN_DEROUTE, r.Refus); Assert.IsEmpty(r.Ordres);
        }

        [Test] public void Un_monde_qui_ne_repond_pas_se_dit()
        {
            var l = new LiaisonDuChamp("grande-12", 7, _ => RecuIntention.Absente("coupé")); l.Ordonner(new[] { Tenir(0) }, "Halte"); Assert.AreEqual("le monde n'a pas reçu l'ordre", Attendre(l).Single().Refus);
            var panne = new LiaisonDuChamp("grande-12", 7, new FauxMonde { Panne = new InvalidOperationException("la pièce manque") }.Deposer); panne.Ordonner(new[] { Tenir(0) }, "Halte"); panne.Confier(false, "reprise"); var r = Attendre(panne); Assert.AreEqual(2, r.Count, "le geste d'après part quand même"); Assert.IsTrue(r.All(x => x.Refus == "la pièce manque"));
            Assert.Throws<ArgumentException>(() => IntentionsDuChamp.Confier(null, 7, true));
        }

        // ---------- L'essai ----------

        static EssaiDeBataille Lu(string ligne) => EssaiDeBataille.Lire(ligne.Split(' '));
        [Test] public void Une_bataille_d_essai_se_demande_sur_la_ligne_de_commande()
        {
            Assert.IsNull(Lu("Forge.exe -forgeCite 10433")); var e = Lu("Forge.exe -forgeBataille 1500,1400 -forgePort 8123"); Assert.AreEqual((1500, 1400, 8123, (string)null), (e.Hommes, e.Adversaires, e.Port, e.Role)); e = Lu("-forgeBataille 900,2000,defenseur"); Assert.AreEqual((CampDeBataille.DEFENSEUR, PanneauLieu.DEFAULT_SERVICE_PORT), (e.Role, e.Port));
            e = Lu("Forge.exe -forgeSiege 2500,20 -forgePort 8123"); Assert.AreEqual((2500, 20, true, 0, 8123, (string)null), (e.Hommes, e.Jours, e.Siege, e.Garnison, e.Port, e.Role)); e = Lu("-forgeSiege 3000,12,defenseur,1800"); Assert.AreEqual((CampDeBataille.DEFENSEUR, 1800), (e.Role, e.Garnison)); Assert.IsFalse(Lu("-forgeBataille 1500,1400").Siege);
            foreach (var faux in new[] { "-forgeSiege", "-forgeSiege 2500", "-forgeSiege 2500,0", "-forgeSiege 2500,20,general", "-forgeSiege 2500,20,defenseur,peu" }) StringAssert.Contains(EssaiDeBataille.ARGUMENT_DU_SIEGE, Assert.Throws<ArgumentException>(() => Lu(faux), faux).Message);
            foreach (var faux in new[] { "-forgeBataille", "-forgeBataille 1500", "-forgeBataille mille,200", "-forgeBataille -5,200", "-forgeBataille 0,200", "-forgeBataille 1500,1400,general" }) StringAssert.Contains(EssaiDeBataille.ARGUMENT, Assert.Throws<ArgumentException>(() => Lu(faux), faux).Message);
        }
    }
}
