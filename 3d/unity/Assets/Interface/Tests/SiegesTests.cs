using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Interface.Editor;
using Forge.Pont;
using NUnit.Framework;
using UnityEngine;

namespace Forge.Interface.Tests
{
    // Le siège des deux côtés du mur : la fiche de l'armée qui assiège, l'avis du capitaine et l'assaut ; la page de la place assiégée, et ses murs à relever.
    public sealed class SiegesTests : BancDeGuerre
    {
        FicheDArmee fiche; Volet volet;
        // L'armée du joueur, tenue, à ce moment ; puis le monde qui avance sous elle.
        void Tenir(string moment, Action<Dictionary<string, object>> changer = null) { Ecran(moment, changer); Images(); fiche = new FicheDArmee(ecran.Cadre, ecran.Etat, ecran.Main, (maison, cellule) => PartieFigee.Ordres()); fiche.Choisir(ecran.Etat.Ordres.Armees[0].Identifiant); fiche.Afficher(); }
        void Avancer(string moment) { Monde(moment); Images(); fiche.Afficher(); }
        // La page d'une province de la partie figée, posée sur cette terre.
        void Ouvrir(string province, long terre)
        {
            var d = O(PartieFigee.Document("provinces-savoie")[province]); d["cell_id"] = (double)terre; var lue = ClientProvince.Relire(PartieFigee.Ecrire(d), terre); Assert.That(lue.Presente, Is.True, lue.Absence); var lecture = new LectureDeProvince((c, m) => lue); lecture.Choisir(terre); PartieFigee.Attendre(() => { lecture.Pas(SAVOIE, 0); return lecture.Montree != null; });
            var page = new PageDeProvince(ecran.Etat, ecran.Main, lecture, _ => "montagne").Page; volet = new Volet(ecran.Cadre, new[] { page }); ecran.Main.Recrire = volet.Recrire; volet.Montrer(page); Relire();
        }
        // Ce que la page demande au monde revient aux images suivantes ; elle se récrit, comme à chaque lecture du pays.
        void Relire() { Images(); volet.Recrire(); volet.Afficher(); Canvas.ForceUpdateCanvases(); }
        // Les rangées de chiffres montrées, de haut en bas : à la page d'une province, celle du siège vient la dernière.
        static string[][] Chiffres(Transform racine) => racine.GetComponentsInChildren<RectTransform>(false).Where(t => t.name == "Chiffres").OrderByDescending(t => t.position.y).Select(t => Rangee(t)).ToArray();
        static bool Tenu(Transform racine, string nom) => JugesDeLEcran.Commande(racine, nom).image.sprite == MatieresCabinet.De(Plaque.Choisi);

        // --- Ce qui mène au siège -----------------------------------------------------------------------------------------------------------------

        // Sur la carte, sa ligne garde la terre assiégée ; un écran qui montre le siège lui-même y mène autrement.
        [Test] public void Sa_ligne_mene_au_siege()
        {
            Ecran("siege"); Images(); var gardees = new List<long>(); var menees = new List<long>(); ecran.Main.Garder = gardees.Add; var liste = new ListeDesAffaires(ecran.Cadre, ecran.Etat, ecran.Main); liste.Afficher(); Assert.That(ecran.Etat.Sieges.Select(s => s.CellId), Is.EqualTo(new[] { LYON }), "échantillon vide : aucun siège");
            Cliquer(liste.Cadre, "Lyon"); Assert.That(gardees, Is.EqualTo(new[] { LYON })); ecran.Main.Siege = menees.Add; Cliquer(liste.Cadre, "Lyon"); Assert.That((gardees.Count, menees.Count), Is.EqualTo((1, 1))); Assert.That(menees[0], Is.EqualTo(LYON));
        }

        // --- L'armée qui assiège -------------------------------------------------------------------------------------------------------------------

        [Test] public void La_fiche_dit_ce_qui_defend_la_place_ce_qu_on_batit_et_l_avis_du_capitaine()
        {
            Tenir("travaux"); JugesDeLEcran.Juger(fiche.Cadre, IDENTIFIANTS); Assert.That(Chiffres(fiche.Cadre).Single(), Is.EqualTo(new[] { TexteDuMonde.Nombre(2240), TexteDuMonde.Nombre(2355) + " m", "0", "200", "2", "2" })); Assert.That(Ligne(fiche.Cadre, FicheDArmee.OUVRAGE), Is.EqualTo(new[] { "Prochaine machine", "dans 5 jours" })); Assert.That(Bulle(fiche.Cadre, FicheDArmee.OUVRAGE), Does.Contain("Bras au travail : 200"));
            Assert.That(Ligne(fiche.Cadre, FicheDArmee.AVIS), Is.EqualTo(new[] { "Un assaut serait", "incertain" })); Assert.That(Bulle(fiche.Cadre, FicheDArmee.AVIS), Does.Contain("Vos hommes : " + TexteDuMonde.Nombre(4000)).And.Contain("Garnison : " + TexteDuMonde.Nombre(2240)).And.Contain("une chance sur deux : " + MotsDuPays.Part(1.2341564070703352)));
            // Tout est bâti : plus rien à attendre, une brèche ouverte, et l'avis a changé.
            Avancer("siege"); JugesDeLEcran.Juger(fiche.Cadre, IDENTIFIANTS); Assert.That(Chiffres(fiche.Cadre).Single(), Is.EqualTo(new[] { TexteDuMonde.Nombre(2240), TexteDuMonde.Nombre(2355) + " m", "1", "175", "1", "2" })); Assert.That(Offertes(FicheDArmee.OUVRAGE), Is.Zero); Assert.That(Ligne(fiche.Cadre, FicheDArmee.AVIS), Is.EqualTo(new[] { "Un assaut serait", "gagné d'avance" }));
        }
        int Offertes(string ligne) => fiche.Cadre.GetComponentsInChildren<RectTransform>(false).Count(t => t.name == ligne);

        [Test] public void L_assaut_s_ordonne_d_un_clic_et_se_tient_pour_demain()
        {
            Tenir("siege"); Assert.That((Tenu(fiche.Cadre, FicheDArmee.DONNER_L_ASSAUT), Tenu(fiche.Cadre, FicheDArmee.ASSIEGER)), Is.EqualTo((false, true))); Assert.That(Ligne(fiche.Cadre, FicheDArmee.ROUTE)[0], Is.EqualTo("Siège de Lyon")); Cliquer(fiche.Cadre, FicheDArmee.DONNER_L_ASSAUT); Attendre(() => demandes.Count > 0 && !ecran.Main.Depot.EnVol); Assert.That(demandes, Is.EqualTo(new[] { "donner_l_assaut 0" }));
            Avancer("ordre_d_assaut"); JugesDeLEcran.Juger(fiche.Cadre, IDENTIFIANTS); Assert.That((Tenu(fiche.Cadre, FicheDArmee.DONNER_L_ASSAUT), Tenu(fiche.Cadre, FicheDArmee.ASSIEGER)), Is.EqualTo((true, true))); Assert.That(Ligne(fiche.Cadre, FicheDArmee.ROUTE), Is.EqualTo(new[] { "Assaut de Lyon", "demain" }));
        }
        // L'échelle d'une toile peut trembler d'un cheveu sous 1, où un texte s'écrit un corps plus petit. Revenue à 1, chaque boîte a de nouveau la mesure de ce qui s'y dessine.
        [Test] public void Une_echelle_qui_tremble_ne_colle_pas_les_mots()
        {
            Tenir("siege"); foreach (float echelle in new[] { .99999994f, 1 }) { ecran.Toile.scaleFactor = echelle; Images(); fiche.Afficher(); } Assert.That(DefautsDeLEcran.Textes(fiche.Cadre).Count(), Is.GreaterThan(6), "échantillon vide"); Assert.That(DefautsDeLEcran.Debordent(fiche.Cadre), Is.Empty);
        }
        [Test] public void Un_assaut_refuse_dit_pourquoi()
        {
            Tenir("repoussee"); Eteinte(fiche.Cadre, FicheDArmee.DONNER_L_ASSAUT, "Vos hommes se relèvent du dernier assaut : encore 5 jours"); Avancer("relevee"); Eteinte(fiche.Cadre, FicheDArmee.DONNER_L_ASSAUT, "encore 4 jours");
            // Une place dont le monde ne juge pas l'assaut : le geste reste, sans avis.
            Tenir("siege", m => O(O(L(m["ordres"], "armees")[0])["assaut"])["avis"] = null); JugesDeLEcran.Juger(fiche.Cadre, IDENTIFIANTS); Assert.That(Ligne(fiche.Cadre, FicheDArmee.AVIS), Is.Empty); Assert.That(JugesDeLEcran.Commande(fiche.Cadre, FicheDArmee.DONNER_L_ASSAUT).interactable, Is.True);
        }
        // L'armée qu'une bataille attend la livre d'abord : la fiche y mène, et n'a plus d'assaut à donner.
        [Test] public void Une_bataille_qui_attend_passe_devant_l_assaut()
        {
            Tenir("place"); JugesDeLEcran.Juger(fiche.Cadre, IDENTIFIANTS); Assert.That(Offerte(fiche.Cadre, FicheDArmee.DONNER_L_ASSAUT), Is.False); Assert.That(Ligne(fiche.Cadre, FicheDArmee.ROUTE), Is.EqualTo(new[] { "Assaut de Lyon", "à livrer" })); ecran.Bataille.Fermer(); Images(); Assert.That(ecran.Bataille.Ouverte, Is.False); Cliquer(fiche.Cadre, FicheDArmee.VOIR_LA_BATAILLE); Images(); Assert.That(ecran.Bataille.Montree, Is.EqualTo(0));
        }
        [Test] public void Une_armee_en_campagne_n_a_ni_place_ni_assaut()
        {
            Tenir("rase_campagne"); JugesDeLEcran.Juger(fiche.Cadre, IDENTIFIANTS); Assert.That(Chiffres(fiche.Cadre), Is.Empty); Assert.That((Offertes(FicheDArmee.AVIS), Offertes(FicheDArmee.OUVRAGE)), Is.EqualTo((0, 0))); Assert.That(Ligne(fiche.Cadre, FicheDArmee.ROUTE), Is.EqualTo(new[] { "Bataille à Chambéry", "à livrer" }));
        }

        // --- La place assiégée ---------------------------------------------------------------------------------------------------------------------

        [Test] public void La_page_d_une_place_assiegee_dit_ce_qui_la_defend()
        {
            Ecran("assiegee"); Images(); Ouvrir("chambery", CHAMBERY); JugesDeLEcran.Juger(volet.Cadre, IDENTIFIANTS); Assert.That(Ligne(volet.Cadre, PageDeProvince.ASSIEGEANT), Is.EqualTo(new[] { "Seigneur de Lyon", TexteDuMonde.Nombre(2500) })); var rangees = Chiffres(volet.Cadre); Assert.That(rangees.Length, Is.EqualTo(2)); Assert.That(rangees[1], Is.EqualTo(new[] { TexteDuMonde.Nombre(2200), TexteDuMonde.Nombre(1625) + " m", "2", "125", "1", "2" }));
            Assert.That(volet.Cadre.GetComponentsInChildren<UnityEngine.UI.Text>(false).Count(t => t.text.StartsWith("Siège")), Is.EqualTo(1), "le siège se dit deux fois : l'alerte et la page");
        }
        // Du côté de l'assiégeant, la ligne mène à son armée ; sans siège, la page n'en dit rien.
        [Test] public void La_page_d_une_place_qu_on_assiege_mene_a_l_armee()
        {
            Ecran("travaux"); Images(); long? tenue = null; ecran.Main.Armee = id => tenue = id; Ouvrir("france", LYON); JugesDeLEcran.Juger(volet.Cadre, IDENTIFIANTS); Assert.That(Ligne(volet.Cadre, PageDeProvince.ASSIEGEANT), Is.EqualTo(new[] { "Savoie", TexteDuMonde.Nombre(4000) })); Assert.That(JugesDeLEcran.Montre(volet.Cadre, "Prochaine machine"), Is.True); Cliquer(volet.Cadre, PageDeProvince.ASSIEGEANT); Assert.That(tenue, Is.EqualTo(0)); Assert.That(Offerte(volet.Cadre, PageDeProvince.REPARER), Is.False);
            Ouvrir("chambery", CHAMBERY); Assert.That(Chiffres(volet.Cadre).Length, Is.EqualTo(1)); Assert.That(Ligne(volet.Cadre, PageDeProvince.ASSIEGEANT), Is.Empty);
        }

        [Test] public void Les_murs_abimes_se_relevent_de_la_page_de_leur_province()
        {
            // Le prix se lit au survol ; ce que le monde refuse est éteint, avec sa raison.
            Ecran("assiegee"); Images(); Ouvrir("chambery", CHAMBERY); Eteinte(volet.Cadre, PageDeProvince.REPARER, "Grenier insuffisant"); string prix = Bulle(volet.Cadre, PageDeProvince.REPARER); foreach (string dit in new[] { "Durée : 19 jours", "Ouvriers : 40 par jour", "Grain des journées : " + MotsDuPays.Masse(2256), "Pierre : " + MotsDuPays.Masse(190400), "Bois : " + MotsDuPays.Masse(1344), "Planches : " + MotsDuPays.Masse(1008) }) Assert.That(prix, Does.Contain(dit)); Assert.That(demandes, Is.Empty);
            // Offert, il part d'un clic, et dit aussitôt qu'il est pour demain.
            Ecran("assiegee", m => O(m["devis"])["refus"] = null); Images(); Ouvrir("chambery", CHAMBERY); Cliquer(volet.Cadre, PageDeProvince.REPARER); Attendre(() => demandes.Count > 0 && !ecran.Main.Depot.EnVol); Assert.That(demandes, Is.EqualTo(new[] { "reparer_les_murs 10433" })); Relire(); Eteinte(volet.Cadre, PageDeProvince.REPARER, PageDeProvince.DEMAIN);
        }
        // Des murs qui tiennent n'ont pas de prix : aucun geste. Et l'on ne relève pas ceux d'un autre.
        [Test] public void Rien_a_relever_rien_a_montrer()
        {
            Ecran("assiegee", m => { var d = O(m["devis"]); d["refus"] = "les murs et les portes tiennent : rien à réparer"; foreach (string cle in new[] { "avance_kg", "bois_kg", "bras_par_jour", "grain_kg", "journees", "jours", "pierre_kg", "planches_kg" }) d.Remove(cle); }); Images(); Ouvrir("chambery", CHAMBERY); Assert.That(Offerte(volet.Cadre, PageDeProvince.AMELIORER), Is.True, "échantillon vide : la page n'offre rien"); Assert.That(Offerte(volet.Cadre, PageDeProvince.REPARER), Is.False);
            Ecran("assiegee"); Images(); foreach (var (province, terre) in new[] { ("france", PartieFigee.CHAMBERY), ("vassal", PartieFigee.CHAMBERY) }) { ecran.Main.Reparation(terre); Ouvrir(province, terre); Assert.That(ecran.Main.Reparation(terre)?.Chiffre, Is.True, "échantillon vide : le monde ne donne pas de prix"); Assert.That(Offerte(volet.Cadre, PageDeProvince.REPARER), Is.False, province); }
        }
    }
}
