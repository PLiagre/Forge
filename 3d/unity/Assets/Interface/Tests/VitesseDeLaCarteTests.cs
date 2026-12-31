using System;
using System.Linq;
using System.Reflection;
using Forge.Pont;
using Forge.Pont.Tests;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.TestTools.Constraints;
using Is = UnityEngine.TestTools.Constraints.Is;

namespace Forge.Interface.Tests
{
    // Ce que coûte une image de la carte : les villes, les noms des pays, ceux de l'atlas et les étiquettes se règlent sur la vue à chacune. Ce qu'ils y allouent, le
    // ramasse-miettes le reprend d'un coup, et le joueur voit la carte buter. La caméra est celle du jeu : droite de loin, penchée de près.
    public sealed class VitesseDeLaCarteTests
    {
        EuropeDeCarte europe; Action calques;
        [OneTimeSetUp] public void Poser() { europe = new EuropeDeCarte(paysage: Paysage); europe.Guerre.LecteurDuJoueur = () => "grande-12"; calques = (Action)Delegate.CreateDelegate(typeof(Action), europe.Calques, typeof(CalquesCarte).GetMethod("LateUpdate", BindingFlags.Instance | BindingFlags.NonPublic)); }
        [OneTimeTearDown] public void Fermer() => europe?.Dispose();

        // Un lieu par cellule, nommé là où la carte a une ville : de près, il se bâtit, son nom s'écrit et ceux des pays s'effacent, comme dans le jeu. Sa province y a sa vigne et sa forteresse.
        static PaysageLu Paysage(CarteLue lue) => PaysageDeTest.De(lue.Cellules.Select(c => { VilleDeCarte ville = c.Villes.FirstOrDefault(); PointCarte ici = ville != null ? ville.Position : c.Contour[0].Exterieur[0]; return new PaysageDeTest.Lieu(c.CellId, ici.X, ici.Y, ville?.Nom, ville != null ? PaysageLu.VILLE : PaysageLu.VILLAGE, maisons: ville != null ? 60 : 12).Avec(ville != null ? new[] { "vignoble", "forteresse" } : new string[0]); }).ToArray());

        [Test] public void Suivre_la_vue_ne_laisse_rien_au_ramasse_miettes([Values(1820f, 900f, 455f, 60f, 12f)] float demi)
        {
            Camera camera = europe.Carte.camera; Vector2 ici = europe.Ici(europe.Carte.Lue.Cellules.SelectMany(c => c.Villes).OrderByDescending(v => v.Population).First().Position); float pixel = 2f * demi / EuropeDeCarte.ECRAN_PX;
            var vue = new VueDeCarte(new Bounds(Vector3.zero, new Vector3(7200f, 1f, 4000f)), camera.aspect); Assert.That(vue.DemiMax, Is.GreaterThanOrEqualTo(demi), "échantillon faussé : la vue ne monte pas jusque-là");
            Assert.That(europe.Guerre.PaysDuJoueur, Is.Not.Null, "échantillon vide : personne ne joue"); Assert.That(europe.Villes.Posees, Is.GreaterThan(50), "échantillon vide");
            // La vue, sur la ville la plus peuplée, va et vient d'un pixel par image : tout se replace, et aucun nom n'entre à l'écran ni n'y change de place, ce qui le ferait recomposer.
            void Images(int n) { for (int i = 0; i < n; i++) { vue.Centrer(ici + new Vector2(i % 2 * pixel, 0f), demi); vue.Poser(camera, europe.Carte.transform); europe.Villes.Pas(); europe.Guerre.SuivreLaVue(); europe.Atlas.SuivreLaVue(); calques(); } }
            bool surLaTerre = demi < SolDeCarte.DEMI_DE_LA_TERRE_KM; Images(4); Assert.That(europe.Carte.Sol.DePres, Is.EqualTo(surLaTerre ? 1f : 0f), "échantillon faussé : ce n'est pas la hauteur du jeu"); if (surLaTerre) Assert.That(europe.Calques.NomsDesLieux.Montres.Count, Is.GreaterThan(0), "échantillon vide : aucun lieu ne s'écrit");
            Assert.That(() => Images(4), Is.Not.AllocatingGCMemory(), "à " + demi + " km de demi-hauteur, suivre la vue alloue");
        }
    }
}
