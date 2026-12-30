using System;
using System.Collections.Generic;
using System.Linq;
using NUnit.Framework;
using UnityEngine;

namespace Forge.Pont.Tests {
    // Les soldats, les tentes et les engins de la carte : ce qu'une armée fait et sa force se voient, sa marche regarde où elle va, son siège ce qu'il assiège, et sa bannière domine
    // toujours les siens.
    public sealed class TroupesDeCarteTests {
        private TroupesDeCarte troupes; private static readonly EtatDArmee[] ETATS = { EtatDArmee.Marche, EtatDArmee.Camp, EtatDArmee.Siege };
        [SetUp] public void Lever() => troupes = TroupesDeCarte.Lever();
        [TearDown] public void Fermer() => troupes.Dispose();

        [Test] public void Une_armee_plus_forte_a_plus_de_monde_et_chaque_etat_a_sa_forme() {
            Assert.AreEqual((0, 1, 1, 2), (TroupesDeCarte.Force(TroupesDeCarte.HOMMES_D_UNE_ARMEE - 1), TroupesDeCarte.Force(TroupesDeCarte.HOMMES_D_UNE_ARMEE), TroupesDeCarte.Force(TroupesDeCarte.HOMMES_D_UN_OST - 1), TroupesDeCarte.Force(TroupesDeCarte.HOMMES_D_UN_OST)));
            var formes = new HashSet<Mesh>(); var dessins = new HashSet<Mesh>();
            foreach (EtatDArmee etat in ETATS) for (int force = 0; force < TroupesDeCarte.FORCES; force++) {
                TroupesDeCarte.Groupe g = troupes.Dresser(etat, force, TroupesDeCarte.CAPS / 4); Assert.IsTrue(formes.Add(g.Maillage) && g.Maillage.GetIndexCount(0) > 0, etat + " " + force + " : la forme d'une autre armée, ou vide"); Assert.AreEqual(TroupesDeCarte.Nom(etat), g.Maillage.name);
                Assert.IsTrue(dessins.Add(troupes.ALaPlume(etat, force, true).Image), etat + " " + force + " : le dessin d'une autre armée"); Assert.AreSame(g, troupes.Dresser(etat, force, TroupesDeCarte.CAPS / 4), "le même groupe se refait");
                if (force > 0) Assert.Greater(g.Maillage.vertexCount, troupes.Dresser(etat, force - 1, TroupesDeCarte.CAPS / 4).Maillage.vertexCount, etat + " : une armée plus forte n'a pas plus de monde");
                // La bannière se voit de partout : plus haute qu'un cavalier, au milieu des siens.
                Assert.Greater(g.Haut.y, 3.5f, etat + " " + force + " : la bannière ne domine pas"); Assert.Less(new Vector2(g.Haut.x, g.Haut.z).magnitude, g.Demi + 0.5f, etat + " " + force + " : la bannière est loin des siens"); Assert.IsTrue(g.Demi > 0.8f && g.Demi < 4.5f, etat + " " + force + " : " + g.Demi + " m de demi-largeur");
            }
        }

        [Test] public void Une_marche_regarde_ou_elle_va_et_un_siege_ce_qu_il_assiege() {
            Assert.AreEqual((0, 4, 8, 12), (TroupesDeCarte.Cap(Vector2.up), TroupesDeCarte.Cap(Vector2.right), TroupesDeCarte.Cap(Vector2.down), TroupesDeCarte.Cap(Vector2.left))); Assert.AreEqual(0, TroupesDeCarte.Cap(new Vector2(-0.01f, 1f)), "le tour ne se referme pas");
            Assert.AreEqual(TroupesDeCarte.CAPS, Enumerable.Range(0, TroupesDeCarte.CAPS).Select(c => troupes.Dresser(EtatDArmee.Marche, 0, c).Maillage).Distinct().Count(), "deux caps ont la même forme");
            // Vers l'est puis vers l'ouest, le porteur de bannière a fait un demi-tour autour du milieu.
            Vector3 levant = troupes.Dresser(EtatDArmee.Marche, 1, 4).Haut, couchant = troupes.Dresser(EtatDArmee.Marche, 1, 12).Haut; Assert.Greater(new Vector2(levant.x, levant.z).magnitude, 0.3f, "échantillon vide : la bannière est au milieu"); Assert.Less(new Vector2(levant.x + couchant.x, levant.z + couchant.z).magnitude, 0.12f, "la marche ne tourne pas");
            // Un siège a deux côtés, en miroir ; un camp n'en a qu'un.
            Vector3 est = troupes.Dresser(EtatDArmee.Siege, 1, 4).Haut, ouest = troupes.Dresser(EtatDArmee.Siege, 1, 12).Haut; Assert.Less(est.x, -0.5f, "vers l'est, la bannière du siège n'est pas derrière"); Assert.AreEqual(-est.x, ouest.x, 1e-3f, "le siège ne se retourne pas");
            Assert.AreSame(troupes.Dresser(EtatDArmee.Camp, 1, 4), troupes.Dresser(EtatDArmee.Camp, 1, 12)); Assert.AreNotSame(troupes.ALaPlume(EtatDArmee.Marche, 1, true), troupes.ALaPlume(EtatDArmee.Marche, 1, false), "la plume ne dessine qu'un sens de marche");
        }

        [Test] public void Le_dessin_d_une_armee_tient_dans_sa_case_avec_sa_banniere() {
            foreach (EtatDArmee etat in ETATS) foreach (bool est in new[] { true, false }) for (int force = 0; force < TroupesDeCarte.FORCES; force++) {
                TroupesDeCarte.Dessin d = troupes.ALaPlume(etat, force, est); string quoi = etat + " " + force; Vector3[] coins = d.Banniere.vertices; float large = coins.Max(p => p.x) - coins.Min(p => p.x), haute = coins.Max(p => p.y) - coins.Min(p => p.y);
                Assert.IsTrue(d.Gauche > 0.1f && d.Droite > 0.1f && d.Gauche <= 0.5f && d.Droite <= 0.5f && d.Haut > 0.4f && d.Haut <= 1f - troupes.Pied, quoi + " : le dessin sort de sa case ou n'y est pas : " + d.Gauche + ", " + d.Droite + ", " + d.Haut);
                Assert.IsTrue(large > 0.12f && haute > 0.12f && Mathf.Abs(haute / large - 1.2f) < 0.2f, quoi + " : une bannière de " + large + " × " + haute); Assert.IsTrue(coins.All(p => p.x >= -d.Gauche - 0.02f && p.x <= d.Droite + 0.02f && p.y <= d.Haut + 0.02f), quoi + " : la bannière sort du dessin");
            }
        }

        // Vue de haut, une figurine se renverse vers la caméra ; de biais elle reste debout.
        [Test] public void Une_figurine_se_montre_de_face_a_toute_hauteur() {
            Assert.AreEqual(TroupesDeCarte.Penche(0f) - 20f, TroupesDeCarte.Penche(20f), 1e-3f); Assert.Greater(TroupesDeCarte.Penche(0f), 40f, "vue d'en haut, on ne voit que des casques"); Assert.AreEqual(0f, TroupesDeCarte.Penche(80f));
            Assert.AreEqual(TroupesDeCarte.PX_PAR_METRE, TroupesDeCarte.PxParMetre(12f)); Assert.AreEqual(TroupesDeCarte.PX_PAR_METRE_DE_LOIN, TroupesDeCarte.PxParMetre(400f), 1e-3f); Assert.Greater(TroupesDeCarte.PxParMetre(50f), TroupesDeCarte.PxParMetre(90f));
            // Elles passent devant les routes, et leur bannière à la plume devant leur dessin.
            Assert.Greater(troupes.Figurines.renderQueue, Resources.Load<Shader>(FormesDeCarte.SHADER).renderQueue); Assert.Greater(troupes.Bannieres.renderQueue, troupes.Dessins.renderQueue); Assert.GreaterOrEqual(troupes.Figurines.FindPass("Porter"), 0, "les figurines ne portent pas d'ombre");
        }
    }
}
