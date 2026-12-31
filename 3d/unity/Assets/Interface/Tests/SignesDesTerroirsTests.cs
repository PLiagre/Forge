using System.Collections.Generic;
using System.IO;
using System.Linq;
using Forge.Pont;
using Forge.Interface.Editor;
using Forge.Pont.Tests;
using NUnit.Framework;
using UnityEngine;

namespace Forge.Interface.Tests
{
    // Ce que les provinces ont bâti, sur l'Europe figée : chaque terre qui a une ville y a son vignoble et sa forteresse. Celle de Lyon fait des fromages, et son moulin ne se dessine pas ; Chambéry, que
    // la carte ne pose qu'en siège de l'atlas, a des brebis.
    public sealed class SignesDesTerroirsTests
    {
        const long CHAMBERY = 10433, LYON = 10424, PARIS = 10322, MILAN = 10466;
        EuropeDeCarte europe; SignesDesTerroirs Signes => europe.Calques.Terroirs;
        [OneTimeSetUp] public void Poser()
        {
            europe = new EuropeDeCarte(paysage: lue => Paysage(lue, LYON));
            europe.Calques.LecteurDesLieux = () => Lecture<LieuxLus>.De(EuropeDeTest.LieuxEurope); europe.Calques.LecteurDuCommerce = _ => Lecture<CommerceLu>.De(EuropeDeTest.CommerceEurope);
        }
        [OneTimeTearDown] public void Fermer() => europe?.Dispose();
        [SetUp] public void Politique() => Choisir(ModeDeCarte.Politique);

        static PointCarte Chambery => EuropeDeTest.AtlasEurope.Sieges.Single(s => s.Nom == "Chambéry").Point;
        static PaysageLu Paysage(CarteLue lue, long fromagere) => PaysageDeTest.De(lue.Cellules.Select(c =>
        {
            VilleDeCarte ville = c.Villes.FirstOrDefault(); PointCarte ici = ville != null ? ville.Position : c.CellId == CHAMBERY ? Chambery : c.Contour[0].Exterieur[0];
            return new PaysageDeTest.Lieu(c.CellId, ici.X, ici.Y, ville?.Nom).Avec(c.CellId == CHAMBERY ? new[] { "bergerie" } : ville == null ? new string[0] : c.CellId == fromagere ? new[] { "moulin", "alpage" } : new[] { "forteresse", "vignoble" });
        }).ToArray());
        void Choisir(ModeDeCarte mode) { europe.Calques.Legende.BoutonDu(mode).Clic.onClick.Invoke(); europe.Villes.Pas(); europe.Peindre(); }
        Vector2 Bourg(long cellule) => europe.Ici(cellule == CHAMBERY ? Chambery : europe.Carte.Lue.Cellules.Single(c => c.CellId == cellule).Villes.First().Position);
        List<(long cellule, string dessin, Rect place)> De(long cellule) => Signes.Montres.Where(m => m.cellule == cellule).ToList();

        // Les cases de la planche, dans l'ordre où le dessin les range, sont celles que la carte lit ; chacune est un bâtiment du monde, et son dessin laisse vide ce que la carte en compte.
        [Test] public void Les_dessins_sont_ceux_de_la_planche_et_des_batiments_du_monde()
        {
            var fiche = (Dictionary<string, object>)LecteurJson.LireObjet(File.ReadAllText("Assets/ForgeLocal3D/Montagne/Modeles/encres-de-carte.json"))["terroirs"]; CollectionAssert.AreEqual((List<object>)fiche["dessins"], SignesDesTerroirs.DESSINS);
            Assert.That(SignesDesTerroirs.PIED, Is.EqualTo((double)fiche["pied"] / (double)fiche["case"]).Within(1e-6)); var planche = Resources.Load<Texture2D>(SignesDesTerroirs.RESSOURCE); Assert.That(planche, Is.Not.Null); Assert.That(planche.width, Is.EqualTo(planche.height * SignesDesTerroirs.DESSINS.Count));
            var servis = ((List<object>)((Dictionary<string, object>)PartieFigee.Document("provinces-savoie")["chambery"])["batiments"]).Select(b => (string)((Dictionary<string, object>)b)["nature"]).ToList(); Assert.That(servis.Count, Is.GreaterThan(10), "échantillon vide"); foreach (string dessin in SignesDesTerroirs.DESSINS) Assert.That(servis, Does.Contain(dessin), dessin + " n'est pas un bâtiment du monde");
            int cote = planche.height; var cible = RenderTexture.GetTemporary(planche.width, cote, 0, RenderTextureFormat.ARGB32, RenderTextureReadWrite.Linear); var avant = RenderTexture.active; var copie = new Texture2D(planche.width, cote, TextureFormat.RGBA32, false, true); Color32[] texels;
            try { Graphics.Blit(planche, cible); RenderTexture.active = cible; copie.ReadPixels(new Rect(0, 0, planche.width, cote), 0, 0, false); texels = copie.GetPixels32(); } finally { RenderTexture.active = avant; RenderTexture.ReleaseTemporary(cible); Object.DestroyImmediate(copie); }
            for (int d = 0; d < SignesDesTerroirs.DESSINS.Count; d++)
            {
                int gauche = cote, droite = 0, bas = cote, haut = 0; for (int y = 0; y < cote; y++) for (int x = 0; x < cote; x++) if (texels[y * planche.width + d * cote + x].a > 25) { gauche = Mathf.Min(gauche, x); droite = Mathf.Max(droite, x + 1); bas = Mathf.Min(bas, y); haut = Mathf.Max(haut, y + 1); }
                string quoi = SignesDesTerroirs.DESSINS[d] + " tient de " + gauche + " à " + droite + " et de " + bas + " à " + haut + " sur " + cote; Assert.That(Mathf.Min(gauche, Mathf.Min(cote - droite, bas)), Is.GreaterThanOrEqualTo(SignesDesTerroirs.VIDE * cote - 1f), quoi); Assert.That(cote - haut, Is.GreaterThanOrEqualTo(SignesDesTerroirs.VIDE_EN_HAUT * cote - 1f), quoi); Assert.That(droite - gauche, Is.GreaterThan(cote / 2), quoi);
            }
        }

        // Au pied du bourg, la spécialité touche la ville par l'est, puis vient la forteresse ; un bâtiment sans dessin n'en a pas. Un siège de l'atlas est une ville comme les autres.
        [Test] public void Une_province_montre_sa_specialite_puis_sa_forteresse_a_l_est_de_sa_ville()
        {
            const float DEMI = 120f, COTE = SignesDesTerroirs.COTE * EuropeDeCarte.ECRAN_PX / CalquesCarte.ECRAN_DE_REFERENCE_PX; foreach (var (cellule, dessins) in new[] { (LYON, new[] { "alpage" }), (PARIS, new[] { "vignoble", "forteresse" }), (CHAMBERY, new[] { "bergerie" }) })
            {
                Vector2 bourg = Bourg(cellule); europe.Voir(bourg, DEMI); var siens = De(cellule).ToList(); Assert.That(siens.Select(m => m.dessin).ToArray(), Is.EqualTo(dessins), cellule.ToString()); var ville = europe.Villes.MiniatureEn(bourg); Assert.That(ville, Is.Not.Null, "échantillon vide : pas de ville en " + cellule); float est = 800f + ville.Value.est * EuropeDeCarte.ECRAN_PX / (2f * DEMI);
                foreach (var m in siens) { Assert.That(m.place.xMin, Is.InRange(est, est + .1f * COTE), m.dessin + " : sa place à l'est"); Assert.That(m.place.yMin, Is.InRange(EuropeDeCarte.ECRAN_PX / 2f - .1f * COTE, EuropeDeCarte.ECRAN_PX / 2f + .1f * COTE), m.dessin + " : son pied"); Assert.That(m.place.height, Is.InRange(.7f * COTE, COTE)); est = m.place.xMax; }
            }
            // La miniature à l'écran est bien celle de la planche, là où le relevé la dit.
            var images = Object.FindObjectsByType<UnityEngine.UI.RawImage>(FindObjectsSortMode.None).Where(i => i.name == SignesDesTerroirs.NOM && i.isActiveAndEnabled).ToList(); Assert.That(images.Count, Is.EqualTo(Signes.Montres.Count).And.Positive); Assert.That(images.All(i => i.texture == Resources.Load<Texture2D>(SignesDesTerroirs.RESSOURCE) && !i.raycastTarget), Is.True);
            Assert.That(images.Select(i => Mathf.RoundToInt(i.uvRect.x * SignesDesTerroirs.DESSINS.Count)).OrderBy(i => i).ToArray(), Is.EqualTo(Signes.Montres.Select(m => SignesDesTerroirs.DESSINS.ToList().IndexOf(m.dessin)).OrderBy(i => i).ToArray()));
        }

        // Du plus près au plus loin, sur le nord de l'Italie où les villes se serrent : aucun dessin ne couvre un nom, une ville ni un autre dessin ; ceux qui le feraient attendent, et la plupart se voient de près.
        [Test] public void Un_dessin_ne_couvre_ni_un_nom_ni_une_ville_ni_un_autre()
        {
            int caches = 0; var parVue = new List<int>();
            foreach (float demi in new[] { 100f, 200f, 320f, 440f })
            {
                europe.Voir(Bourg(MILAN), demi); var montres = Signes.Montres; Assert.That(montres.Count, Is.GreaterThan(1), "échantillon vide à " + demi + " km"); var autres = new List<(string quoi, Rect place)>();
                autres.AddRange(europe.Calques.PlacesDesVilles.Select(r => ("un nom de ville", r))); autres.AddRange(europe.LettresDesPays().Select(r => ("un nom de pays", r))); autres.AddRange(europe.LettresDeLAtlas().Select(r => ("un nom de l'atlas", r)));
                autres.AddRange(europe.Villes.EmprisesDesVilles.Select(r => ("une ville", r))); autres.AddRange(europe.Villes.EmprisesDesCapitales.Select(r => ("une capitale", r))); Assert.That(autres.Count, Is.GreaterThan(3), "échantillon vide à " + demi + " km");
                for (int i = 0; i < montres.Count; i++) { foreach (var (quoi, place) in autres) Assert.That(montres[i].place.Overlaps(place), Is.False, montres[i].dessin + " de " + montres[i].cellule + " couvre " + quoi + ", à " + demi + " km"); for (int j = i + 1; j < montres.Count; j++) Assert.That(montres[i].place.Overlaps(montres[j].place), Is.False, "deux dessins se touchent, à " + demi + " km"); }
                var ecran = new Rect(0, 0, 1600, EuropeDeCarte.ECRAN_PX); caches += europe.Carte.Lue.Cellules.Count(c => c.Villes.Count > 0 && ecran.Contains((Vector2)europe.Carte.camera.WorldToScreenPoint(new Vector3(Bourg(c.CellId).x, 0f, Bourg(c.CellId).y))) && De(c.CellId).Count == 0); parVue.Add(montres.Count);
            }
            Assert.That(caches, Is.Positive, "échantillon vide : rien n'avait à attendre, " + string.Join(", ", parVue));
        }

        // Ils suivent les villes en miniature : ni sur la carte d'un mode qui se lit par sa teinte, ni de plus loin qu'elles, ni quand la vue est descendue sur le bourg.
        [Test] public void Les_dessins_suivent_les_villes_en_miniature()
        {
            Vector2 bourg = Bourg(PARIS); Assert.That(Signes.Servis, Is.EqualTo(europe.Carte.Lue.Cellules.Count(c => c.Villes.Count > 0 || c.CellId == CHAMBERY)).And.GreaterThan(40));
            foreach (ModeDeCarte mode in System.Enum.GetValues(typeof(ModeDeCarte))) { Choisir(mode); europe.Voir(bourg, 120f); Assert.That(De(PARIS).Count, Is.EqualTo(mode == ModeDeCarte.Politique || mode == ModeDeCarte.Relief || mode == ModeDeCarte.Commerce ? 2 : 0), mode.ToString()); }
            Choisir(ModeDeCarte.Politique); const float SEUIL = VillesDeCarte.KM_PAR_PIXEL_DES_VILLES * CalquesCarte.ECRAN_DE_REFERENCE_PX / 2f; europe.Voir(bourg, 1.05f * SEUIL); Assert.That(Signes.Montres, Is.Empty, "de loin"); europe.Voir(bourg, 12f); Assert.That(europe.Villes.Efface, Is.EqualTo(1f), "échantillon faussé : la vue n'est pas sur le bourg"); Assert.That(Signes.Montres, Is.Empty, "de près"); europe.Voir(bourg, 120f); Assert.That(De(PARIS).Count, Is.EqualTo(2), "ils ne reviennent pas");
        }

        // Une province qui bâtit prend son dessin dès que son paysage est relu, et celle qui perd le sien n'en garde rien.
        [Test] public void Un_paysage_relu_change_les_dessins()
        {
            var paysage = typeof(CarteDessinee).GetProperty(nameof(CarteDessinee.Paysage)); var avant = europe.Carte.Paysage; europe.Voir(Bourg(PARIS), 120f); Assert.That(De(PARIS).Select(m => m.dessin).ToArray(), Is.EqualTo(new[] { "vignoble", "forteresse" }));
            try { paysage.SetValue(europe.Carte, Paysage(europe.Carte.Lue, PARIS)); europe.Peindre(); Assert.That(De(PARIS).Select(m => m.dessin).ToArray(), Is.EqualTo(new[] { "alpage" })); } finally { paysage.SetValue(europe.Carte, avant); europe.Peindre(); }
        }
    }
}
