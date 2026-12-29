using System.Collections.Generic;
using System.Linq;
using Forge.Interface.Editor;
using Forge.Pont;
using NUnit.Framework;
using UnityEngine;

namespace Forge.Interface.Tests
{
    // Les écus peints d'après les armes servies : chacun montre ses émaux, deux armes différentes ne se confondent pas, et rien ne sort de l'écu.
    public sealed class BlasonsTests
    {
        static readonly ArmesLues Servies = PartieFigee.Armes().Donnees; static Dictionary<string, Color32[]> peints;
        [OneTimeSetUp] public void Peindre() { Blasons.De(Servies, "puissance-20", Color.gray); if (peints == null) peints = Servies.Toutes.AsParallel().ToDictionary(a => a.Pays, a => Blasons.Peindre(a.Ecu)); Assert.That(peints.Count, Is.GreaterThan(50), "échantillon vide : trop peu d'armes servies"); }

        // La part des points de l'écu dont la couleur est plus près de cet émail que de tout autre.
        static float Part(Color32[] ecu, string email)
        {
            int vus = 0, siens = 0; foreach (Color32 p in ecu) { if (p.a < 255) continue; vus++; if (LePlusPres(p) == email) siens++; } return siens / (float)vus;
        }
        static string LePlusPres(Color32 p)
        {
            Vector3 Teinte(Color c) { float clair = Mathf.Max(.05f, Mathf.Max(c.r, Mathf.Max(c.g, c.b))); return new Vector3(c.r, c.g, c.b) / clair + Vector3.one * (clair * .8f); } Vector3 v = Teinte(p); return EcuLu.EMAUX.OrderBy(e => (Teinte(MatieresCabinet.Email(e)) - v).sqrMagnitude).First();
        }
        static IEnumerable<EcuLu> Champs(EcuLu e) => e.Quartiers.Count > 0 ? e.Quartiers.SelectMany(Champs) : new[] { e };
        static Color32 Au(Color32[] ecu, float x, float y) => ecu[Mathf.Clamp((int)((1 - y / Blasons.PROPORTION) * Blasons.HAUTEUR), 0, Blasons.HAUTEUR - 1) * Blasons.LARGEUR + Mathf.Clamp((int)(x * Blasons.LARGEUR), 0, Blasons.LARGEUR - 1)];

        [Test] public void Chaque_ecu_servi_montre_les_emaux_de_ses_champs()
        {
            var fautes = new List<string>(); int vus = 0;
            foreach (var armes in Servies.Toutes) foreach (string email in Champs(armes.Ecu).SelectMany(c => c.Emaux).Distinct()) { vus++; float part = Part(peints[armes.Pays], email); if (part < .04f) fautes.Add(armes.Pays + " (" + armes.Blason + ") : " + email + " sur " + part.ToString("P1") + " de l'écu"); }
            Assert.That(vus, Is.GreaterThan(80), "échantillon vide"); Assert.That(fautes, Is.Empty, string.Join(" ; ", fautes));
        }

        [Test] public void Deux_armes_differentes_ne_se_confondent_pas()
        {
            var toutes = Servies.Toutes.ToList(); var fautes = new List<string>(); int memes = 0;
            for (int i = 0; i < toutes.Count; i++) for (int j = i + 1; j < toutes.Count; j++)
            {
                Color32[] a = peints[toutes[i].Pays], b = peints[toutes[j].Pays]; if (toutes[i].Blason == toutes[j].Blason) { memes++; Assert.That(a, Is.EqualTo(b), toutes[i].Pays + " et " + toutes[j].Pays + " ont le même blason et deux écus"); continue; }
                float ecart = 0; for (int k = 0; k < a.Length; k++) ecart += Mathf.Abs(a[k].r - b[k].r) + Mathf.Abs(a[k].g - b[k].g) + Mathf.Abs(a[k].b - b[k].b); if ((ecart /= 3f * a.Length) < 2f) fautes.Add(toutes[i].Pays + " et " + toutes[j].Pays + " : " + ecart.ToString("0.0"));
            }
            Assert.That(memes, Is.GreaterThan(0), "échantillon vide : aucun blason n'est porté deux fois"); Assert.That(fautes, Is.Empty, "des écus qui se confondent : " + string.Join(" ; ", fautes));
        }

        [Test] public void L_ecu_a_sa_forme_et_rien_n_en_sort()
        {
            foreach (var p in peints)
            {
                Assert.That((Au(p.Value, .5f, .05f).a, Au(p.Value, .5f, 1.1f).a, Au(p.Value, .05f, .1f).a), Is.EqualTo(((byte)255, (byte)255, (byte)255)), p.Key + " : l'écu a un trou");
                Assert.That((Au(p.Value, .03f, 1.17f).a, Au(p.Value, .97f, 1.17f).a, Au(p.Value, .1f, 1.05f).a), Is.EqualTo(((byte)0, (byte)0, (byte)0)), p.Key + " : l'écu déborde sous ses flancs");
            }
        }

        // Le lion de Gueldre regarde celui de Juliers : contourné, il est l'image du même lion dans un miroir.
        [Test] public void Une_piece_contournee_est_en_miroir()
        {
            string Ecu(string contourne) => "{\"armes\":[{\"pays\":\"p\",\"blason\":\"b\",\"ecu\":{\"partition\":\"plein\",\"emaux\":[\"or\"],\"nombre\":1,\"quartiers\":[],\"sur_le_tout\":null,\"pieces\":[{\"piece\":\"lion\",\"emaux\":[\"sable\"],\"nombre\":1,\"place\":\"champ\",\"contourne\":" + contourne + "}]}}]}";
            Color32[] droit = Blasons.Peindre(ClientArmes.Relire(Ecu("false")).Donnees.Toutes[0].Ecu), miroir = Blasons.Peindre(ClientArmes.Relire(Ecu("true")).Donnees.Toutes[0].Ecu); int autres = 0, egaux = 0, L = Blasons.LARGEUR;
            for (int k = 0; k < droit.Length; k++) { bool Sombre(Color32 c) => c.a == 255 && c.r < 110; bool a = Sombre(droit[k]), b = Sombre(miroir[k / L * L + L - 1 - k % L]), ici = Sombre(miroir[k]); if (a == b) egaux++; if (a != ici) autres++; }
            Assert.That(egaux, Is.GreaterThan(.985f * droit.Length), "le lion contourné n'est pas l'image du lion"); Assert.That(autres, Is.GreaterThan(.05f * droit.Length), "contourné ou non, le lion est le même");
        }

        // Une armée se lève en pleine partie : sa bannière se compose à l'avance, avec l'écu de son pays, et l'écran ne fait que les montrer.
        [Test] public void Un_ecu_et_une_banniere_prepares_se_montrent_sans_se_peindre()
        {
            double Montrer(bool prepares)
            {
                ArmesLues armes = PartieFigee.Armes().Donnees; if (prepares) Assert.That(Blasons.Preparer(armes).Wait(60000), Is.True, "les armes ne se préparent pas"); var montre = System.Diagnostics.Stopwatch.StartNew();
                foreach (var a in armes.Toutes.Take(6)) { Assert.That(Blasons.Banniere(armes, a.Pays, Color.gray).width, Is.EqualTo(Blasons.LARGEUR)); if (!prepares) continue; Assert.That(Blasons.De(armes, a.Pays, Color.gray).width, Is.EqualTo(Blasons.LARGEUR)); }
                return montre.Elapsed.TotalMilliseconds;
            }
            double sans = Montrer(false), avec = Montrer(true); Assert.That(avec, Is.LessThan(sans / 4), "six bannières se peignent en " + sans.ToString("0") + " ms, et les mêmes, préparées avec leurs écus, se montrent en " + avec.ToString("0") + " ms");
        }

        // La Norvège au cœur des armes d'Éric : le petit écu cache le croisement des quartiers, et laisse voir chacun.
        [Test] public void Un_petit_ecu_se_pose_au_coeur_du_grand()
        {
            var union = Servies.De("puissance-21"); Assert.That(union.Ecu.SurLeTout, Is.Not.Null, "échantillon vide : l'Union de Kalmar n'a plus d'écu sur le tout"); Color32[] ecu = peints["puissance-21"]; float milieu = Blasons.PROPORTION * .47f;
            var auCoeur = new List<string>(); for (float x = .37f; x < .64f; x += .02f) for (float y = -.15f; y < .1f; y += .02f) auCoeur.Add(LePlusPres(Au(ecu, x, milieu + y)));
            Assert.That(auCoeur.Count(e => e == "gueules"), Is.GreaterThan(auCoeur.Count * .45f), "le petit écu n'est pas de gueules"); Assert.That(auCoeur, Does.Contain("or"), "le lion de Norvège n'y est pas");
            Assert.That(auCoeur.Count(e => e == "azur"), Is.LessThan(auCoeur.Count * .05f), "les quartiers passent sur le petit écu"); Assert.That(Part(ecu, "azur"), Is.GreaterThan(.15f), "le petit écu cache les quartiers");
            Assert.That(Servies.De("puissance-20").Ecu.SurLeTout, Is.Null);
        }
    }
}
