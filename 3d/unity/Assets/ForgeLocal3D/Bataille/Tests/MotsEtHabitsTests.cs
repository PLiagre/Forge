using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Interface;
using Forge.Montagne;
using Forge.Pont;
using Forge.Pont.Tests;
using NUnit.Framework;
using Unity.Mathematics;
using UnityEngine;

namespace Forge.Bataille.Tests
{
    // Ce que l'écran dit de la bataille, et ce que les hommes portent : chaque état et chaque fait du monde a son mot et son signe, et l'habit d'un homme dit son camp.
    public sealed class MotsEtHabitsTests
    {
        static void Existe(string icone) => Assert.IsNotNull(SocleInterface.Planche(icone), "icône absente : " + icone);
        static IEnumerable<BatailleLue> Batailles() { yield return ClientBatailleTests.RaseCampagne; yield return ClientBatailleTests.Assaut; }

        [Test] public void Chaque_etat_d_une_troupe_a_son_mot_et_son_signe()
        {
            var mots = new HashSet<string>(); foreach (Attitude a in Enum.GetValues(typeof(Attitude))) { var (dit, icone) = MotsDeBataille.Fait(a); Assert.IsTrue(mots.Add(dit), a + " se dit comme un autre : " + dit); if (icone != null) Existe(icone); else Assert.AreEqual(Attitude.Immobile, a); } Assert.AreEqual(8, mots.Count);
            foreach (ArmeDeTroupe a in Enum.GetValues(typeof(ArmeDeTroupe))) { Assert.IsNotEmpty(MotsDeBataille.Arme(a)); Existe(MotsDeBataille.SigneDeLArme(a)); }
        }

        // Tout fait que le monde a écrit dans une vraie bataille et un vrai assaut se dit, des deux côtés, avec une icône qui existe.
        [Test] public void Chaque_fait_du_monde_se_dit()
        {
            var vus = new HashSet<string>(); foreach (var b in Batailles()) foreach (var f in b.Deroulement.SelectMany(p => p.Faits)) foreach (bool ami in new[] { false, true })
            {
                bool place = f.Troupe < 0 || f.Genre == FaitDeBataille.PORTE_BRISEE || f.Genre == FaitDeBataille.FEU; var mot = place ? MotsDeBataille.DeLaPlace(f, ami) : MotsDeBataille.Fait(f, b.Troupes, ami); Assert.IsTrue(mot.HasValue, "le fait « " + f.Genre + " » ne se dit pas"); Existe(mot.Value.icone); vus.Add(f.Genre); if (!place) Assert.AreEqual(!ami, mot.Value.dit.Contains("ennemis"), mot.Value.dit);
            }
            foreach (var genre in new[] { FaitDeBataille.CHOC, FaitDeBataille.DEROUTE, FaitDeBataille.RALLIEMENT, FaitDeBataille.ESCALADE, FaitDeBataille.PORTE_BRISEE }) Assert.Contains(genre, vus.ToList(), "les batailles d'épreuve n'en ont aucun");
        }

        [Test] public void Une_issue_se_dit_du_cote_du_joueur()
        {
            Assert.AreEqual("Vos hommes ont rompu.", MotsDeBataille.Issue(IssueDeBataille.DEROUTE, false)); Assert.AreEqual("Les ennemis se sont retirés.", MotsDeBataille.Issue(IssueDeBataille.REPLI, true)); Assert.AreEqual("Les vaincus ont rompu.", MotsDeBataille.Issue(IssueDeBataille.DEROUTE, null));
            // Devant une ville, on dit ce qu'elle devient : prise, sauvée par la nuit, ou l'assaut repoussé.
            Assert.AreEqual(3, new[] { MotsDeBataille.Issue(IssueDeBataille.DEROUTE, true, true), MotsDeBataille.Issue(IssueDeBataille.NUIT, true, false), MotsDeBataille.Issue(IssueDeBataille.DEROUTE, true, false) }.Distinct().Count()); Assert.AreEqual(MotsDeBataille.Issue(IssueDeBataille.DEROUTE, true, true), MotsDeBataille.Issue(IssueDeBataille.DEROUTE, false, true), "une ville prise l'est pour les deux camps"); Assert.AreNotEqual(MotsDeBataille.Issue(IssueDeBataille.NUIT, true), MotsDeBataille.Issue(IssueDeBataille.NUIT, true, false), "devant une ville, la nuit sauve ses murs"); Assert.AreEqual(("0 min", "59 min", "1 h 00", "1 h 30"), (MotsDeBataille.Duree(-4), MotsDeBataille.Duree(3599), MotsDeBataille.Duree(3600), MotsDeBataille.Duree(5400)));
        }

        // ---------- Les habits ----------

        // La couleur d'une étoffe, d'après la teinte que son shader reçoit.
        static Color Rvb(float3 t) => new Color(t.x, t.y, t.z) * FouleDeMontagne.ETOFFE_NEUTRE is Color c ? new Color(c.r, c.g, c.b).gamma : default;
        static readonly string[] CAMPS = { "gueules et argent", "azur et or" };
        static Livree L(int k) => ArmeesDeBataille.ParDefaut()[k];
        static IEnumerable<Habit> Foule(int k, int n = 400) { var l = L(k); for (int i = 0; i < n; i++) yield return HabitsDeBataille.Un(i % Soldats.CORPS.Length, k, l, (uint)(i * 7919 + 13), 0.3f); }

        [Test] public void Une_etoffe_au_moins_dit_le_camp([Values(0, 1)] int k)
        {
            var l = L(k); var autre = L(1 - k); int fideles = 0, tous = 0; float Teinte(Color c) { Color.RGBToHSV(c, out float t, out _, out _); return t; } float Loin(float a, float b) { float d = Mathf.Abs(a - b); return Mathf.Min(d, 1 - d); }
            foreach (var h in Foule(k)) { tous++; var portes = new[] { Rvb(h.livree), Rvb(h.drap) }; bool sien = portes.Any(c => { Color.RGBToHSV(c, out _, out float s, out _); return s > 0.3f && Loin(Teinte(c), Teinte(l.robe)) < 0.06f; }); if (sien) fideles++; Assert.IsFalse(portes.Any(c => { Color.RGBToHSV(c, out _, out float s, out _); return s > 0.45f && Loin(Teinte(c), Teinte(autre.robe)) < 0.03f; }), CAMPS[k] + " : un homme porte la couleur de l'ennemi"); }
            Assert.AreEqual(400, tous); Assert.Greater(fideles, tous * 0.9f, CAMPS[k] + " : ceux qu'on reconnaît");
        }

        [Test] public void Deux_voisins_ne_sont_pas_vetus_pareil_et_rien_n_est_blanc_de_neige()
        {
            foreach (int k in new[] { 0, 1 }) { var foule = Foule(k).ToList(); Assert.Greater(foule.Select(h => (h.livree, h.drap, h.chausses)).Distinct().Count(), 390); foreach (var h in foule) foreach (var c in new[] { Rvb(h.livree), Rvb(h.drap) }) { Color.RGBToHSV(c, out _, out float s, out float v); Assert.IsFalse(v > 0.9f && s < 0.08f, "une étoffe d'un blanc d'émail"); } }
        }

        [Test] public void Deux_armees_de_la_meme_couleur_se_distinguent()
        {
            var garde = L(0); foreach (var seconde in new[] { new Color(0.9f, 0.88f, 0.8f), garde.robe }) { var change = new Livree { robe = garde.robe, seconde = seconde, armes = garde.armes }; HabitsDeBataille.Distinguer(garde, ref change); Assert.Greater(CouleursDesPays.Ecart(garde.robe, change.robe), 26); Assert.AreSame(garde.armes, change.armes, "ses armes ne changent pas"); }
            var loin = L(1); var avant = loin.robe; HabitsDeBataille.Distinguer(garde, ref loin); Assert.AreEqual(avant, loin.robe, "elles se distinguaient déjà");
        }

        // ---------- Qui compose une troupe ----------

        [Test] public void Une_troupe_est_faite_des_hommes_de_son_arme()
        {
            string[] Corps(ArmeDeTroupe arme, bool ville, int sorte = 0, ArmeDeTroupe? origine = null) { var t = new TroupeDeBataille { Arme = arme, Origine = origine ?? arme, Files = 18, HommesAuDepart = 120 }; return Enumerable.Range(0, 120).Select(r => Soldats.CORPS[HabitsDeBataille.Corps(t, r, sorte, ville, (uint)(r * 31 + 7))]).ToArray(); }
            var pietons = Corps(ArmeDeTroupe.Pietons, false); Assert.GreaterOrEqual(pietons.Distinct().Count(), 4, "des gens de toute sorte"); Assert.IsFalse(pietons.Any(c => c == Soldats.CAVALIER || c == Soldats.CAVALIER_LEGER || c == Soldats.ARBALETRIER || c == Soldats.ARCHER)); Assert.IsFalse(pietons.Take(18).Contains(Soldats.MILICIEN), "les mieux armés devant");
            Assert.IsTrue(Corps(ArmeDeTroupe.Cavaliers, false).All(c => c == Soldats.CAVALIER || c == Soldats.CAVALIER_LEGER)); foreach (int s in new[] { 0, 1, 2, 3 }) Assert.AreEqual(1, Corps(ArmeDeTroupe.Tireurs, false, s).Distinct().Count(), "une troupe de tireurs a la même arme"); Assert.Greater(Corps(ArmeDeTroupe.Pietons, true).Count(c => c == Soldats.MILICIEN), pietons.Count(c => c == Soldats.MILICIEN), "une ville se garde avec ses bourgeois");
            Assert.IsTrue(Corps(ArmeDeTroupe.Pietons, false, 0, ArmeDeTroupe.Cavaliers).All(c => c == Soldats.HOMME_D_ARMES || c == Soldats.SERGENT), "un cavalier à pied reste un homme d'armes");
        }
    }
}
