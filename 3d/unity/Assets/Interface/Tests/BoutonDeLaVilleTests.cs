using System.Collections.Generic;
using System.Linq;
using Forge.Interface.Editor;
using Forge.Pont;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.UI;
using Object = UnityEngine.Object;

namespace Forge.Interface.Tests
{
    // Le bouton de la ville, en bas à droite de la vraie carte : visible une fois la maison servie, actif seulement si le service dit sa capitale bâtie ; un clic
    // passe par le passage à la capitale posé sur la carte, avec la scène et le siège servis.
    public sealed class BoutonDeLaVilleTests
    {
        const string SCENE_SERVIE = "3d/unity/Assets/ForgeLocal3D/Desert/Scenes/Forge_Desert_Ville_ksar_des_sept_puits.unity";
        static readonly DateDuMonde Jour = new DateDuMonde(1400, 2);
        static readonly FicheJouable Zab = new FicheJouable("seigneurie-6", "Banou Mozni", "seigneurie", 4, new IdentiteDePays("seigneurie-6", "Émirat du Zab"),
            new[] { new IdentiteDePays("seigneurie-6", "Émirat du Zab") }, new SiegeJouable("Biskra", "Biskra", 10103), null, new VilleJouable(true, SCENE_SERVIE, null));
        static readonly FicheJouable Valois = new FicheJouable("grande-3", "Valois", "grande maison", 40, new IdentiteDePays("puissance-2", "France"),
            new[] { new IdentiteDePays("puissance-2", "France") }, new SiegeJouable("Paris", "Paris", 10200), null,
            new VilleJouable(false, null, "la ville de Paris n'est pas encore bâtie en 3D ; seule Biskra l'est"));

        GameObject racine; CabinetDeCarte cabinet; LecturePartie partie; PassageALaCapitale passage; readonly List<string> chargees = new List<string>();
        [SetUp] public void Ouvrir()
        {
            chargees.Clear(); PassageALaCapitale.PrendreCelluleRemise(string.Empty);
            racine = new GameObject("Carte de contrôle", typeof(CarteDessinee), typeof(HorlogeDeCarte), typeof(FicheDeCellule), typeof(ReperesDeDepart));
            passage = racine.AddComponent<PassageALaCapitale>(); passage.ChargerScene = nom => chargees.Add(nom);
            cabinet = racine.AddComponent<CabinetDeCarte>(); cabinet.Construire();
            partie = new LecturePartie(() => null, _ => null, () => null, _ => null); cabinet.Partie = partie;
        }
        [TearDown] public void Fermer() { racine.GetComponent<CarteDessinee>().Arreter(); Object.DestroyImmediate(racine); }

        static void Poser(object cible, string nom, object valeur) => cible.GetType().GetProperty(nom).GetSetMethod(true).Invoke(cible, new[] { valeur });
        void Servir(string maison, params FicheJouable[] fiches)
        {
            Poser(partie, "Monde", Lecture<MondeAvecMaisonLu>.De(new MondeAvecMaisonLu(new MondeLu(1, Jour, 0, new CelluleDuMonde[0]), maison)));
            Poser(partie, "Jouables", fiches.Length == 0 ? null : Lecture<JouablesLus>.De(new JouablesLus(1, Jour, fiches)));
            cabinet.Afficher();
        }
        Button Bouton => racine.GetComponentsInChildren<Button>(true).Single(b => b.name == BoutonDeLaVille.NOM);

        [Test] public void Sans_maison_choisie_le_bouton_est_cache()
        {
            Assert.That(Bouton.gameObject.activeSelf, Is.False, "visible avant toute lecture");
            Servir(null, Zab, Valois); Assert.That(Bouton.gameObject.activeSelf, Is.False, "visible sans maison du joueur");
            Assert.That(Bouton.transform.parent.name, Is.EqualTo(EcranDuPays.NOM));
        }

        [Test] public void Pour_la_France_il_est_grise_et_son_infobulle_dit_la_raison_servie()
        {
            Servir("grande-3", Zab, Valois);
            Assert.That(Bouton.gameObject.activeSelf, Is.True); Assert.That(Bouton.interactable, Is.False);
            Assert.That(cabinet.Ville.Refus, Is.EqualTo("La ville de Paris n'est pas encore bâtie en 3D ; seule Biskra l'est."));
            Assert.That(Bouton.GetComponent<Infobulle>().Phrase, Is.EqualTo("Entrer dans la ville\nParis, votre capitale.\n" + cabinet.Ville.Refus + "\nTouche V")); Assert.That(cabinet.Ville.Phrase, Is.EqualTo(Bouton.GetComponent<Infobulle>().Phrase));
            Bouton.onClick.Invoke(); CollectionAssert.IsEmpty(chargees, "le bouton grisé a ouvert une ville"); Assert.That(passage.SceneDemandee, Is.Null);
            Assert.That(TexteDuMonde.Interdit(cabinet.Ville.Phrase, "grande-3", "puissance-2"), Is.Null);
        }

        [Test] public void Pour_le_Zab_il_ouvre_le_ksar_sur_le_siege_servi_une_seule_fois()
        {
            Servir("seigneurie-6", Zab, Valois);
            Assert.That(Bouton.gameObject.activeSelf && Bouton.interactable, Is.True, "le bouton du Zab n'est pas actif");
            Assert.That(cabinet.Ville.Phrase, Is.EqualTo("Entrer dans la ville\nBiskra, votre capitale.\nTouche V")); Assert.That(JugesDeLEcran.Montre(Bouton.transform, "Entrer à Biskra"), Is.True, "le bouton ne dit pas où il mène");
            Bouton.onClick.Invoke();
            CollectionAssert.AreEqual(new[] { TerresAvecKit.Scenes["seigneurie-6"] }, chargees, "la scène servie n'est pas celle du ksar");
            Assert.That(PassageALaCapitale.PrendreCelluleRemise(TerresAvecKit.Scenes["seigneurie-6"]), Is.EqualTo(10103L), "la remise ne porte pas le siège servi");
            cabinet.Afficher(); Assert.That(Bouton.interactable, Is.False, "le bouton reste actif après la descente");
            Bouton.onClick.Invoke(); Assert.That(chargees.Count, Is.EqualTo(1), "la ville s'ouvre deux fois");
        }

        [Test] public void Sans_fiche_lue_ou_sans_monde_il_reste_visible_et_grise()
        {
            Servir("seigneurie-6"); Assert.That(Bouton.gameObject.activeSelf, Is.True); Assert.That(Bouton.interactable, Is.False);
            Assert.That(cabinet.Ville.Refus, Is.EqualTo(BoutonDeLaVille.LECTURE));
            Servir("seigneurie-6", Zab); Assert.That(Bouton.interactable, Is.True);
            Poser(partie, "Monde", Lecture<MondeAvecMaisonLu>.Absent("service coupé")); cabinet.Afficher();
            Assert.That(Bouton.gameObject.activeSelf, Is.True, "une coupure cache le bouton"); Assert.That(Bouton.interactable, Is.False, "une coupure laisse le bouton actif");
        }

        // Une maison qui n'a plus un lieu à elle n'est plus de celles qu'on peut prendre : sa ville s'ouvre encore, avec ses plaies, et le bouton dit à qui elle est.
        [Test] public void Une_capitale_perdue_s_ouvre_encore_et_dit_qui_la_tient()
        {
            Poser(partie, "Maison", Lecture<MaisonLue>.De(new MaisonLue("grande-12", "Savoie", new SiegeDeMaison(10433, 0, "Chambéry", null), new LieuTenu[0], new Dictionary<string, string>()))); Servir("grande-12", Zab, Valois);
            Assert.That(cabinet.Ville.Refus, Is.Null); Assert.That(Bouton.interactable, Is.True); Assert.That(JugesDeLEcran.Montre(Bouton.transform, "Voir Chambéry"), Is.True, "le bouton ne dit pas où il mène"); Assert.That(cabinet.Ville.Phrase, Is.EqualTo("Entrer dans la ville\nChambéry est perdue.\nTouche V"));
            Bouton.onClick.Invoke(); CollectionAssert.AreEqual(new[] { TerresAvecKit.Scenes["grande-12"] }, chargees); Assert.That(PassageALaCapitale.PrendreCelluleRemise(TerresAvecKit.Scenes["grande-12"]), Is.EqualTo(10433L), "la remise ne porte pas le siège servi");
            // Qui la tient se lit sur la carte.
            var toile = new GameObject("Toile de contrôle", typeof(RectTransform), typeof(Canvas)); try { var seul = new BoutonDeLaVille(toile.transform, () => partie, (s, c) => true, c => c == 10433 ? "Seigneur de Lyon" : null); seul.Afficher(); Assert.That(seul.Phrase, Is.EqualTo("Entrer dans la ville\nChambéry est perdue.\nTenue par : Seigneur de Lyon\nTouche V")); Assert.That(TexteDuMonde.Interdit(seul.Phrase, "grande-12"), Is.Null); } finally { Object.DestroyImmediate(toile); }
            // Une ville que le jeu ne dessine pas ne s'ouvre pas.
            Poser(partie, "Maison", Lecture<MaisonLue>.De(new MaisonLue("grande-3", "Valois", new SiegeDeMaison(10200, 0, "Paris", null), new LieuTenu[0], new Dictionary<string, string>()))); Servir("grande-3", Zab); Assert.That(Bouton.interactable, Is.False); Assert.That(cabinet.Ville.Refus, Is.EqualTo(BoutonDeLaVille.PERDUE));
        }

        // Les deux capitales, courte et longue : le bouton prend la largeur de son libellé et ne recouvre ni les modes de la carte ni leur légende.
        [Test] public void Il_ne_recouvre_ni_les_modes_de_la_carte_ni_leur_legende()
        {
            var longue = new FicheJouable("grande-7", "Évreux", "grande maison", 9, new IdentiteDePays("puissance-7", "Navarre"), new[] { new IdentiteDePays("puissance-7", "Navarre") }, new SiegeJouable("Saint-Jean-Pied-de-Port", "Saint-Jean-Pied-de-Port", 10201), null, new VilleJouable(true, SCENE_SERVIE, null));
            foreach (var (maison, fiche) in new[] { ("seigneurie-6", Zab), ("grande-7", longue) })
            {
                Servir(maison, fiche); Canvas.ForceUpdateCanvases(); var toile = racine.transform.Find(EcranDuPays.NOM); RectTransform modes = (RectTransform)toile.Find(LegendeDeCarte.BANDE), legende = (RectTransform)toile.Find(LegendeDeCarte.NOM);
                Assert.That(modes.childCount, Is.EqualTo(System.Enum.GetValues(typeof(ModeDeCarte)).Length), "échantillon vide : aucun mode de carte"); Assert.That(DefautsDeLEcran.Recouvrements(modes, (RectTransform)Bouton.transform, legende), Is.Empty, maison);
                Assert.That(DefautsDeLEcran.Debordent(Bouton.transform), Is.Empty); Assert.That(Bouton.transform.Find("Icône").GetComponent<RawImage>().texture, Is.Not.Null);
            }
        }
    }
}
