using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading;
using Forge.Interface.Editor;
using Forge.Pont;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface.Tests
{
    // La fenêtre d'une bataille, de la rencontre à son bilan, et tout ce qui y mène : les jours arrêtés, l'alerte, les touches du temps, les listes et le menu.
    public sealed class BataillesTests : BancDeGuerre
    {
        const string PREND_PLACE = "Vos hommes prennent place…", LIVRE = "Votre capitaine livre bataille…", SE_RETIRE = "Vos hommes se retirent…"; static readonly string[] LES_TROIS = { FenetreDeBataille.MENER, FenetreDeBataille.CONFIER, FenetreDeBataille.SE_DEROBER };

        FenetreDeBataille Fenetre => ecran.Bataille; Transform Cadre => ecran.Bataille.Cadre;
        string Titre => Cadre.Find("En-tête/Titre").GetComponent<Text>().text; string Jour => Cadre.Find("En-tête/Date").GetComponent<Text>().text;
        // Ce que le camp de gauche ou de droite écrit : son pays, son chef, ce qu'il est.
        string[] Camp(string cote) => new[] { "Pays", "Chef", "Ce qu'il est" }.Select(t => Cadre.Find("Les deux camps/Camp de " + cote + "/" + t).GetComponent<Text>().text).ToArray();
        // Les hommes de chaque camp, puis une ligne de leurs nombres, de gauche à droite.
        string[] Hommes => new[] { "À gauche", "À droite" }.Select(t => Cadre.Find("Forces en présence/" + t).GetComponent<Text>().text).ToArray();
        string[] Nombres(string ligne) => new[] { "À gauche", "À droite" }.Select(t => Cadre.Find("Camp contre camp/" + ligne + "/" + t).GetComponent<Text>().text).ToArray();
        // Ce que disent le lieu, puis la place.
        string[] Dits(int rangee) => Rangee(Cadre.Cast<Transform>().Where(t => t.name == "Chiffres").ElementAt(rangee));
        string[] Gestes => Cadre.Cast<Transform>().Where(t => t.gameObject.activeSelf && t.GetComponent<Button>() != null).Select(t => t.name).ToArray();
        static void EnCours(Dictionary<string, object> moment, string commande = "joueur") { var b = LaBataille(moment); b["etat"] = EngagementLu.EN_COURS; b.Remove("se_derober"); foreach (var c in L(b, "camps").Select(O)) if ((string)c["maison"] == SAVOIE) c["commande"] = commande; }

        // --- Les octets ----------------------------------------------------------------------------------------------------------------------------

        [Test] public void Chaque_geste_s_ecrit_comme_le_monde_le_lit()
        {
            Assert.That(IntentionsDeBataille.Commander(SAVOIE, true), Is.EqualTo("{\"type\":\"commander_ses_batailles\",\"maison\":\"grande-12\",\"valeur\":true}")); Assert.That(IntentionsDeBataille.Commander(SAVOIE, false), Is.EqualTo("{\"type\":\"commander_ses_batailles\",\"maison\":\"grande-12\",\"valeur\":false}"));
            Assert.That(IntentionsDeBataille.Livrer(SAVOIE, 1234567), Is.EqualTo("{\"type\":\"livrer_bataille\",\"maison\":\"grande-12\",\"bataille\":1234567}")); Assert.That(IntentionsDeBataille.SeDerober(SAVOIE, 0), Is.EqualTo("{\"type\":\"se_derober\",\"maison\":\"grande-12\",\"bataille\":0}"));
            Assert.That(IntentionsDeBataille.Confier(SAVOIE, 3), Is.EqualTo("{\"type\":\"confier_bataille\",\"maison\":\"grande-12\",\"bataille\":3,\"confiee\":true}")); Assert.That(IntentionsDeBataille.Confier(SAVOIE, 3, false), Is.EqualTo("{\"type\":\"confier_bataille\",\"maison\":\"grande-12\",\"bataille\":3,\"confiee\":false}"));
            Assert.That(IntentionsDeGuerre.DonnerLAssaut(SAVOIE, 9), Is.EqualTo("{\"type\":\"donner_l_assaut\",\"maison\":\"grande-12\",\"armee\":9}")); Assert.That(IntentionsDeBataille.Livrer("à \"part\"", 1), Does.Contain("\"maison\":\"à \\\"part\\\"\""), "un nom cite ses guillemets");
            // Une maison que le monde n'a pas confirmée n'ordonne rien.
            foreach (var ecrire in new Func<string, string>[] { m => IntentionsDeBataille.Commander(m, true), m => IntentionsDeBataille.Livrer(m, 0), m => IntentionsDeBataille.Confier(m, 0), m => IntentionsDeBataille.SeDerober(m, 0), m => IntentionsDeGuerre.DonnerLAssaut(m, 0) }) foreach (string nulle in new[] { null, " " }) Assert.Throws<ArgumentException>(() => ecrire(nulle));
        }

        // --- La rencontre --------------------------------------------------------------------------------------------------------------------------

        [Test] public void Une_bataille_qui_attend_s_ouvre_une_fois_et_arrete_le_temps()
        {
            vitesse = 2; var e = Ecran("rase_campagne"); Assert.That(e.Etat.QuiAttend, Is.Null, "rien n'est encore lu"); Images(1); Assert.That(Fenetre.Montree, Is.EqualTo(0)); Assert.That(reglees, Is.EqualTo(new[] { 0d }), "le temps ne s'arrête pas"); Assert.That(e.Fenetre.Ouverte, Is.False, "une décision s'ouvre par-dessus la bataille");
            // Remise à plus tard, elle laisse la place aux décisions du pays, l'une après l'autre, et ne se rouvre ni seule ni dans l'écran d'une autre vue.
            Assert.That(e.Reculer(), Is.True); Images(); Assert.That(Fenetre.Ouverte, Is.False, "la bataille remise se rouvre"); Assert.That(PartieFigee.Remettre(e, () => Images(1)), Is.EqualTo(e.Etat.Decisions.Decisions.Select(d => d.Cle)).And.Not.Empty); AutreVue("rase_campagne"); Images(); Assert.That(Fenetre.Ouverte, Is.False, "la bataille remise se rouvre dans une autre vue");
            // Une autre bataille s'ouvre à son tour ; un temps déjà arrêté ne se règle pas.
            Monde("rase_campagne", m => LaBataille(m)["identifiant"] = 4d); Images(); Assert.That(Fenetre.Montree, Is.EqualTo(4)); Assert.That(reglees, Is.EqualTo(new[] { 0d }));
        }

        // Le monde repris d'avant une bataille finie la redonne au même jour, sous le même numéro.
        [Test] public void Dans_une_partie_reprise_la_meme_bataille_s_ouvre_encore()
        {
            var e = Ecran("rase_campagne");
            void Remettre() => PartieFigee.Remettre(e, () => Images(1));
            Images(); Assert.That(Fenetre.Montree, Is.EqualTo(0)); Fenetre.Fermer(); Images(); Remettre(); Assert.That((Fenetre.Ouverte, e.Fenetre.Ouverte), Is.EqualTo((false, false)), "échantillon faussé : elle se rouvre avant la fin");
            Monde("gagnee"); Images(); Remettre(); Assert.That((e.Etat.Affaires != null, e.Etat.QuiAttend == null, Fenetre.Ouverte, e.Fenetre.Ouverte), Is.EqualTo((true, true, false, false)), "échantillon faussé : elle attend encore, ou une autre fenêtre la cache"); Monde("rase_campagne"); Images(); Assert.That(Fenetre.Montree, Is.EqualTo(0), "la bataille d'une partie reprise attend sans le dire");
        }

        [Test] public void La_rencontre_montre_les_deux_camps_et_le_lieu()
        {
            Ecran("rase_campagne"); Images(); JugesDeLEcran.Juger(Cadre, IDENTIFIANTS); Assert.That((Titre, Jour), Is.EqualTo(("Bataille à Chambéry", "")), "le bloc du temps dit déjà le jour"); Assert.That(Camp("gauche"), Is.EqualTo(new[] { "Savoie", "Amédée VIII de Savoie", "Assaillant" })); Assert.That(Camp("droite"), Is.EqualTo(new[] { "France", "Charles VI de Valois", "Défenseur" }));
            Assert.That(Hommes, Is.EqualTo(new[] { TexteDuMonde.Nombre(1500), TexteDuMonde.Nombre(1400) })); Assert.That(Nombres("Piétons"), Is.EqualTo(new[] { "915", "882" })); Assert.That(Nombres("Tireurs"), Is.EqualTo(new[] { "525", "350" })); Assert.That(Nombres("Cavaliers"), Is.EqualTo(new[] { "60", "168" }));
            Assert.That(Dits(0), Is.EqualTo(new[] { "Montagne", "Hiver", "Neige", "4 bois" })); Assert.That(Dits(1), Is.Empty, "une place se dit en rase campagne"); Assert.That(Gestes, Is.EqualTo(LES_TROIS)); foreach (string g in LES_TROIS) Assert.That(JugesDeLEcran.Commande(Cadre, g).interactable, Is.True, g);
            // Attaqué, le joueur reste à gauche.
            Ecran("attaquee"); Images(); Assert.That(Camp("gauche"), Is.EqualTo(new[] { "Savoie", "Amédée VIII de Savoie", "Défenseur" })); Assert.That(Camp("droite")[2], Is.EqualTo("Assaillant")); Assert.That(Hommes, Is.EqualTo(new[] { TexteDuMonde.Nombre(1500), TexteDuMonde.Nombre(1900) }));
        }

        // Le chef qui se bat à la tête de ses hommes porte un signe devant son nom ; après la bataille, celui de ce qu'elle lui a fait. Resté chez lui, il n'en a pas.
        [Test] public void Un_chef_sur_le_champ_se_voit_et_son_sort_se_dit()
        {
            RawImage Signe(string cote) => Cadre.Find("Les deux camps/Camp de " + cote + "/En personne").GetComponent<RawImage>(); string Dit(string cote) => Cadre.Find("Les deux camps/Camp de " + cote + "/Livrée").GetComponent<Infobulle>().Phrase;
            void Mien(Dictionary<string, object> moment, string sort) { var chef = O(L(LaBataille(moment), "camps").Select(O).Single(c => (string)c["maison"] == SAVOIE)["chef"]); chef["presence"] = true; chef["sort"] = sort; }
            Ecran("rase_campagne"); Images(); Assert.That((Signe("gauche").enabled, Signe("droite").enabled), Is.EqualTo((false, false))); Assert.That(Dit("gauche"), Does.Not.Contain("Sur le champ"));
            Ecran("rase_campagne", m => Mien(m, null)); Images(); Assert.That((Signe("gauche").enabled, Signe("droite").enabled), Is.EqualTo((true, false))); Assert.That(Signe("gauche").texture, Is.EqualTo(SocleInterface.Planche("Bataille/capitaine"))); Assert.That(Dit("gauche"), Does.Contain("Sur le champ").And.Contain("en personne")); Assert.That(Camp("gauche")[1], Is.EqualTo("Amédée VIII de Savoie")); JugesDeLEcran.Juger(Cadre, IDENTIFIANTS);
            foreach (var (sort, signe, dit) in new[] { ("tue", "Grandeurs/tombe", "y laisse la vie"), ("blesse", "Bataille/blesse", "une blessure"), (null, "Bataille/capitaine", "indemne") })
            {
                var e = Ecran("gagnee", m => Mien(m, sort)); Images(); Fenetre.Ouvrir(e.Etat.Batailles.Single().Identifiant); Images(); Assert.That(Signe("gauche").texture, Is.EqualTo(SocleInterface.Planche(signe)), dit); Assert.That(Dit("gauche"), Does.Contain(dit)); JugesDeLEcran.Juger(Cadre, IDENTIFIANTS);
            }
        }

        [Test] public void Devant_une_place_la_rencontre_dit_ses_murs_et_ce_qu_on_a_bati_contre_elle()
        {
            Ecran("place"); Images(); JugesDeLEcran.Juger(Cadre, IDENTIFIANTS); Assert.That(Titre, Is.EqualTo("Assaut de Lyon")); Assert.That(Camp("droite"), Is.EqualTo(new[] { "Seigneur de Lyon", "Guilhem", "Défenseur" })); Assert.That(Dits(0), Is.EqualTo(new[] { "Colline", "Hiver", "Boue", "Rivière", "2 bois" })); Assert.That(Dits(1), Is.EqualTo(new[] { "Murée", "1 brèche", "175 échelles", "1 bélier", "2 machines" }));
            // Chez soi, on ne se dérobe pas de ses murs : le geste s'éteint, et dit la raison du monde.
            Ecran("defense"); Images(); JugesDeLEcran.Juger(Cadre, IDENTIFIANTS); Assert.That(Camp("gauche")[2], Is.EqualTo("Défenseur")); Assert.That(Dits(1)[1], Is.EqualTo("2 brèches")); Eteinte(Cadre, FenetreDeBataille.SE_DEROBER, "Vos gens défendent leur ville : on ne se dérobe pas de ses murs"); Assert.That(JugesDeLEcran.Commande(Cadre, FenetreDeBataille.CONFIER).interactable, Is.True);
            // On la défend soi-même, sur ses murs.
            Cliquer(Cadre, FenetreDeBataille.MENER); Attendre(() => demandes.Count > 1); string id = Fenetre.Montree.ToString(); Assert.That(demandes, Is.EqualTo(new[] { "livrer_bataille " + id, "entrer " + id }));
        }

        // --- Les trois gestes ----------------------------------------------------------------------------------------------------------------------

        [Test] public void Mener_livre_la_bataille_puis_ouvre_le_champ()
        {
            Ecran("rase_campagne"); Images(); Cliquer(Cadre, FenetreDeBataille.MENER); Image(); Assert.That(JugesDeLEcran.Montre(Cadre, PREND_PLACE), Is.True); Assert.That(Gestes, Is.Empty, "un second geste s'offre pendant le premier"); JugesDeLEcran.Juger(Cadre, IDENTIFIANTS);
            Attendre(() => demandes.Count > 1); Assert.That(demandes, Is.EqualTo(new[] { "livrer_bataille 0", "entrer 0" })); Images(); Assert.That(demandes.Count, Is.EqualTo(2)); Assert.That(ecran.Main.Depot.Dit, Is.Null, "un geste dont on voit la suite se redit");
        }
        [Test] public void Un_refus_se_dit_et_rend_les_gestes()
        {
            repondre = json => json.Contains("livrer") ? RecuIntention.Refusee(400, "la bataille est déjà engagée") : RecuIntention.AccepteeAu(60); Ecran("rase_campagne"); Images();
            foreach (string geste in new[] { FenetreDeBataille.MENER, FenetreDeBataille.CONFIER }) { demandes.Clear(); Cliquer(Cadre, geste); Attendre(() => !ecran.Main.Depot.EnVol && demandes.Count > 0 && Gestes.Length > 0); Images(); Assert.That(demandes, Is.EqualTo(new[] { "livrer_bataille 0" }), geste); Assert.That(Gestes, Is.EqualTo(LES_TROIS)); Assert.That(ecran.Main.Depot.Dit, Is.EqualTo(geste + " : La bataille est déjà engagée.")); }
            // Un champ qui ne s'ouvre pas, un monde muet : le même retour.
            repondre = _ => RecuIntention.AccepteeAu(60); entrer = _ => false; Cliquer(Cadre, FenetreDeBataille.MENER); Attendre(() => Gestes.Length > 0); Assert.That(ecran.Main.Depot.Dit, Is.EqualTo("Le champ de bataille ne s'ouvre pas.")); achever = _ => Lecture<BatailleLue>.Absent("muet"); Cliquer(Cadre, FenetreDeBataille.CONFIER); Attendre(() => Gestes.Length > 0); Assert.That(ecran.Main.Depot.Dit, Is.EqualTo("La bataille : le monde n'a pas répondu."));
        }

        [Test] public void Confier_fait_trois_demandes_dans_l_ordre_puis_montre_le_bilan()
        {
            using (var finir = new ManualResetEventSlim(false))
            {
                achever = _ => { finir.Wait(5000); return Finie(BatailleLue.FINIE); }; Ecran("rase_campagne"); Images(); Cliquer(Cadre, FenetreDeBataille.CONFIER); Attendre(() => demandes.Count > 2); Assert.That(demandes, Is.EqualTo(new[] { "livrer_bataille 0", "confier_bataille 0 vrai", "achever 0" })); Assert.That(JugesDeLEcran.Montre(Cadre, LIVRE), Is.True); Assert.That(Gestes, Is.Empty);
                // Fermée pendant que le capitaine se bat, aucune autre ne prend sa place, et elle se rouvre sur son bilan.
                Fenetre.Fermer(); Images(); Assert.That((Fenetre.Ouverte, Fenetre.Occupee), Is.EqualTo((false, true))); Fenetre.Ouvrir(9); Assert.That(ecran.Fenetre.Ouverte, Is.False, "l'événement passe devant une bataille qui se livre"); finir.Set(); Images(); Monde("gagnee"); Attendre(() => Fenetre.Ouverte); Assert.That((Fenetre.Montree, Titre), Is.EqualTo(((long?)0, "Victoire à Chambéry"))); Assert.That(demandes.Count, Is.EqualTo(3));
            }
        }
        [Test] public void Une_bataille_que_le_capitaine_ne_finit_pas_revient_au_joueur()
        {
            var finir = new ManualResetEventSlim(false); achever = _ => { finir.Wait(5000); return Finie(BatailleLue.EN_COURS); }; Ecran("rase_campagne"); Images(); Cliquer(Cadre, FenetreDeBataille.CONFIER); Attendre(() => demandes.Count > 2); Fenetre.Fermer(); Monde("rase_campagne", m => EnCours(m, "capitaine")); Images(); Assert.That(Fenetre.Ouverte, Is.False); finir.Set(); Attendre(() => Fenetre.Ouverte && Gestes.Length > 0); Assert.That(Gestes, Is.EqualTo(new[] { FenetreDeBataille.REPRENDRE, FenetreDeBataille.CONFIER }));
            // Reprise à son capitaine, elle s'ouvre là où elle en est ; confiée de nouveau, il n'y a plus qu'à l'achever.
            demandes.Clear(); Cliquer(Cadre, FenetreDeBataille.CONFIER); Attendre(() => demandes.Count > 0 && Gestes.Length > 0); Assert.That(demandes, Is.EqualTo(new[] { "achever 0" })); demandes.Clear(); Cliquer(Cadre, FenetreDeBataille.REPRENDRE); Attendre(() => demandes.Count > 1); Assert.That(demandes, Is.EqualTo(new[] { "confier_bataille 0 faux", "entrer 0" }));
        }
        [Test] public void Une_bataille_engagee_se_reprend_ou_se_confie()
        {
            Ecran("rase_campagne", m => EnCours(m)); Images(); JugesDeLEcran.Juger(Cadre, IDENTIFIANTS); Assert.That(Gestes, Is.EqualTo(new[] { FenetreDeBataille.REPRENDRE, FenetreDeBataille.CONFIER }), "on ne se dérobe plus d'une bataille engagée"); Cliquer(Cadre, FenetreDeBataille.REPRENDRE); Attendre(() => demandes.Count > 0); Assert.That(demandes, Is.EqualTo(new[] { "entrer 0" }));
            Ecran("rase_campagne", m => EnCours(m)); Fenetre.Ouvrir(0); Images(); demandes.Clear(); Cliquer(Cadre, FenetreDeBataille.CONFIER); Attendre(() => demandes.Count > 1); Assert.That(demandes, Is.EqualTo(new[] { "confier_bataille 0 vrai", "achever 0" }));
        }

        [Test] public void Se_derober_ferme_la_fenetre_quand_le_monde_l_a_pris()
        {
            Ecran("rase_campagne"); Images(); Cliquer(Cadre, FenetreDeBataille.SE_DEROBER); Image(); Assert.That(JugesDeLEcran.Montre(Cadre, SE_RETIRE), Is.True); Attendre(() => demandes.Count > 0 && !ecran.Main.Depot.EnVol); Assert.That(demandes, Is.EqualTo(new[] { "se_derober 0" }));
            Monde("rase_campagne", m => { var b = LaBataille(m); b["etat"] = EngagementLu.DEROBEE; b["retient"] = false; b["derobade"] = 0d; b.Remove("se_derober"); }); Images(); Assert.That((Fenetre.Ouverte, Fenetre.Occupee), Is.EqualTo((false, false)));
        }

        // Sans service, on ne mène ni ne confie : les gestes le disent.
        [Test] public void Sans_monde_les_gestes_s_eteignent()
        {
            Ecran("rase_campagne"); Images(); ecran.Partie.Service = null; ecran.Etat.Recrire(); Images(1); foreach (string g in new[] { FenetreDeBataille.MENER, FenetreDeBataille.CONFIER }) Eteinte(Cadre, g, CabinetDeCarte.SANS_MONDE); Assert.That(demandes, Is.Empty);
        }

        // --- Le bilan ------------------------------------------------------------------------------------------------------------------------------

        // `place` : ce qui s'écrit de la place, ou des vivres pris ; un dommage que l'assaut a épargné ne s'écrit pas.
        [TestCase("gagnee", "Victoire à Chambéry", "Repli", true)] [TestCase("perdue", "Défaite à Chambéry", "Repli", false)] [TestCase("prise", "Victoire à Lyon", "Déroute", true, "Place prise", "738 t de grain")] [TestCase("perte", "Défaite à Chambéry", "Déroute", false, "Place prise", "3 maisons brûlées", "428 t de grain")] [TestCase("repoussee", "Défaite à Lyon", "Repli", false, "Place tenue")]
        public void Le_bilan_compte_chaque_homme(string moment, string titre, string fin, bool gagnee, params string[] place)
        {
            Ecran(moment); Images(); Assert.That(Fenetre.Ouverte, Is.False, "un bilan s'ouvre sans qu'on le demande"); Fenetre.Ouvrir(0); Images(); JugesDeLEcran.Juger(Cadre, IDENTIFIANTS); Assert.That(Titre, Is.EqualTo(titre)); Assert.That(JugesDeLEcran.Montre(Cadre, fin), Is.True); Assert.That(Camp("gauche")[0], Is.EqualTo("Savoie")); Assert.That((Camp("gauche")[2], Camp("droite")[2]), Is.EqualTo(gagnee ? ("Vainqueur", "Vaincu") : ("Vaincu", "Vainqueur")));
            var b = ecran.Etat.Bataille(0); Assert.That(Jour, Is.EqualTo(TexteDuMonde.Date(b.Date))); var camps = new[] { b.CampDe(SAVOIE), b.Contre(b.CampDe(SAVOIE)) }; string[] Des(Func<CampEngage, long> n) => camps.Select(c => TexteDuMonde.Nombre(n(c))).ToArray(); Assert.That(Hommes, Is.EqualTo(Des(c => c.Hommes))); Assert.That(Nombres("Morts"), Is.EqualTo(Des(c => c.Bilan.Morts))); Assert.That(Nombres("Blessés"), Is.EqualTo(Des(c => c.Bilan.Blesses))); Assert.That(Nombres("Fuyards"), Is.EqualTo(Des(c => c.Bilan.Fuyards))); Assert.That(Nombres("Restent"), Is.EqualTo(Des(c => c.Bilan.Restent)));
            foreach (var c in camps) Assert.That(c.Bilan.Morts + c.Bilan.Blesses + c.Bilan.Fuyards + c.Bilan.Restent, Is.EqualTo(c.Hommes)); Assert.That(Dits(0), Is.Empty, "le lieu se dit encore après la bataille"); Assert.That(Dits(1), Is.EqualTo(place)); if (place.Length > 0) Assert.That(Bulle(Cadre, "Chiffre"), Does.Contain("Pans de mur abattus : 0").And.Contain("Maisons brûlées"));
            Assert.That(Gestes, Is.EqualTo(new[] { FenetreDeBataille.FERMER })); Assert.That(Bulle(Cadre, "Fermer"), Does.Not.Contain("en attente")); Cliquer(Cadre, FenetreDeBataille.FERMER); Images(); Assert.That((Fenetre.Ouverte, Fenetre.Occupee), Is.EqualTo((false, false))); Assert.That(demandes, Is.Empty);
        }
        // Le seigneur qui perd sa dernière terre garde au bilan les armes du pays pour qui il se battait ; le joueur, les siennes.
        [Test] public void Un_seigneur_sans_terre_garde_les_armes_de_son_camp()
        {
            string savoie = terres.PaysDe(CHAMBERY), france = terres.PaysDe(LYON); Assert.That(terres.Terres.Where(t => t.Maitre == BatailleFigee.SEIGNEUR_DE_LYON).Select(t => t.Pays).Distinct(), Is.EqualTo(new[] { france }), "échantillon faussé : ses terres ne sont pas d'un seul pays");
            void Juger(string quand) { Ecran("prise"); Fenetre.Ouvrir(0); Images(); foreach (var (cote, pays) in new[] { ("gauche", savoie), ("droite", france) }) { var siennes = ecran.Etat.Armes.De(pays); Assert.That(siennes, Is.Not.Null, "échantillon vide : " + pays + " n'a pas d'armes"); Assert.That(Cadre.Find("Les deux camps/Camp de " + cote + "/Écu").GetComponent<RawImage>().texture, Is.SameAs(Blasons.De(siennes.Ecu)), quand + ", à " + cote); } }
            Juger("avant"); terres = new TerresDeLaCarte(terres.Tick, terres.Date, terres.Pays, terres.Terres.Select(t => t.Maitre == BatailleFigee.SEIGNEUR_DE_LYON ? new TerreLue(t.CellId, SAVOIE, savoie, SAVOIE) : t)); Juger("sans terre");
        }
        // Dans un pays étranger à la bataille, l'assaillant est à gauche, et personne n'a gagné ni perdu.
        [Test] public void La_bataille_des_autres_se_lit_sans_victoire()
        {
            Ecran("gagnee", m => O(L(LaBataille(m), "camps")[0])["maison"] = "puissance-20"); Fenetre.Ouvrir(0); Images(); Assert.That(ecran.Etat.Batailles, Is.Empty, "échantillon faussé : c'est la bataille du joueur"); Assert.That(Titre, Is.EqualTo("Bataille à Chambéry")); Assert.That((Camp("gauche")[2], Camp("droite")[0]), Is.EqualTo(("Vainqueur", "France"))); JugesDeLEcran.Juger(Cadre, IDENTIFIANTS);
        }

        // --- Ouvrir et fermer ----------------------------------------------------------------------------------------------------------------------

        [Test] public void Fermee_elle_se_rouvre_du_temps_de_l_alerte_et_des_touches()
        {
            var e = Ecran("rase_campagne"); Images(); Assert.That(Bulle(Cadre, "Fermer"), Does.Contain("Laisse la bataille en attente"));
            foreach (var (nom, rouvrir) in new (string, Action)[] { ("le temps", () => Cliquer(e.Temps.Cadre, BlocDuTemps.BATAILLE)), ("l'alerte", () => ClicSurLAlerte("bataille")), ("Espace", () => Assert.That(TouchesDuTemps.Detour(), Is.True)), ("une page", () => e.Main.Bataille(0)) })
            {
                Cliquer(Cadre, "Fermer"); Images(2); e.Fenetre.Fermer(); Images(2); Assert.That(Fenetre.Ouverte, Is.False); rouvrir(); Images(1); Assert.That(Fenetre.Montree, Is.EqualTo(0), nom + " ne rouvre pas la bataille");
            }
        }
        // Échap ferme ce qui est devant ; Entrée n'engage jamais une rencontre, reprend une bataille engagée et ferme un bilan.
        [Test] public void Echap_et_Entree()
        {
            var e = Ecran("rase_campagne"); Images(); Assert.That(e.Fenetre.Valider(), Is.False, "Entrée engage des hommes"); Images(); Assert.That(demandes, Is.Empty); e.Fenetre.Decider(e.Etat.Decisions.Decisions[0].Cle); Assert.That(e.Reculer(), Is.True); Assert.That((e.Fenetre.Ouverte, Fenetre.Ouverte), Is.EqualTo((false, true)), "la petite fenêtre est devant"); Assert.That(e.Reculer(), Is.True); Assert.That(Fenetre.Ouverte, Is.False); Assert.That(e.Reculer(), Is.False);
            Ecran("rase_campagne", m => EnCours(m)); Fenetre.Ouvrir(0); Images(); Assert.That(ecran.Fenetre.Valider(), Is.True); Attendre(() => demandes.Count > 0); Assert.That(demandes, Is.EqualTo(new[] { "entrer 0" })); Ecran("gagnee"); Fenetre.Ouvrir(0); Images(); Assert.That(ecran.Fenetre.Valider(), Is.True); Assert.That(Fenetre.Ouverte, Is.False);
        }
        // Demandée avant que le monde l'ait dite, au retour du champ, elle s'ouvre dès qu'il la dit ; celle qu'il ne connaît pas s'oublie.
        [Test] public void Une_bataille_demandee_trop_tot_attend_le_monde()
        {
            Ecran("travaux"); Fenetre.Ouvrir(0); Assert.That((Fenetre.Ouverte, Fenetre.Occupee), Is.EqualTo((false, true))); Images(); Assert.That(Fenetre.Occupee, Is.True, "elle s'oublie avant que le monde ait eu le temps de répondre"); Monde("gagnee"); Images(); Assert.That(Titre, Is.EqualTo("Victoire à Chambéry")); Fenetre.Ouvrir(99); Images(); Assert.That((Fenetre.Ouverte, Fenetre.Occupee), Is.EqualTo((false, true)), "une bataille se montre sous les traits d'une autre"); Passer(9); Images(2); Assert.That((Fenetre.Ouverte, Fenetre.Occupee), Is.EqualTo((false, false)));
        }
        // À toute taille d'interface et sur un petit écran, elle tient sous le bandeau et ne couvre pas le temps.
        [TestCase(1920, 1080, 100)] [TestCase(1280, 720, 100)] [TestCase(1920, 1080, 140)] [TestCase(1280, 1024, 120)] public void Elle_tient_a_l_ecran(int largeur, int hauteur, int taille)
        {
            var vue = new GameObject("caméra de la toile").AddComponent<Camera>(); var texture = new RenderTexture(largeur, hauteur, 16); vue.targetTexture = texture;
            try
            {
                foreach (var (moment, demander) in new[] { ("place", false), ("perte", true) })
                {
                    var e = Ecran(moment); e.Toile.renderMode = RenderMode.ScreenSpaceCamera; e.Toile.worldCamera = vue; var echelle = e.Objet.GetComponent<CanvasScaler>(); echelle.enabled = false; echelle.referenceResolution = EcranDuPays.REFERENCE * 100 / taille; echelle.enabled = true; if (demander) Fenetre.Ouvrir(0); Images(); e.Fenetre.Fermer(); Canvas.ForceUpdateCanvases(); Assert.That(Fenetre.Ouverte, Is.True);
                    Assert.That(DefautsDeLEcran.HorsDeLEcran(e.Bataille.Cadre), Is.Empty); Assert.That(DefautsDeLEcran.Recouvrements(e.Bataille.Cadre, e.Bandeau.Cadre), Is.Empty); Assert.That(DefautsDeLEcran.Recouvrements(e.Bataille.Cadre, e.Temps.Cadre), Is.Empty); e.Toile.worldCamera = null; e.Toile.renderMode = RenderMode.ScreenSpaceOverlay;
                }
            }
            finally { vue.targetTexture = null; UnityEngine.Object.DestroyImmediate(texture); UnityEngine.Object.DestroyImmediate(vue.gameObject); }
        }

        // --- Ce qui y mène -------------------------------------------------------------------------------------------------------------------------

        [Test] public void Le_temps_arrete_montre_la_bataille_a_la_place_de_ses_reglages()
        {
            var e = Ecran("rase_campagne"); Images(); bool Vitesses() => Enumerable.Range(1, 5).Any(i => e.Temps.Cadre.Find("Vitesse " + i).gameObject.activeSelf); Assert.That((e.Temps.Pause.Geste.Nom, Vitesses()), Is.EqualTo((BlocDuTemps.BATAILLE, false))); Assert.That(e.Temps.Pause.Clic.interactable, Is.True); Assert.That(Bulle(e.Temps.Cadre, BlocDuTemps.BATAILLE), Does.Contain("Bataille à Chambéry").And.Contain("Savoie : " + MotsDuPays.Hommes(1500)).And.Contain("France : " + MotsDuPays.Hommes(1400))); JugesDeLEcran.Juger(e.Temps.Cadre, IDENTIFIANTS);
            Monde("gagnee"); Images(); Assert.That((e.Temps.Pause.Geste.Nom, Vitesses()), Is.EqualTo((BlocDuTemps.PAUSE, true)), "la bataille livrée retient encore le temps"); Assert.That(TouchesDuTemps.Detour(), Is.False, "Espace n'arrête plus le temps");
            // L'horloge l'annonce avant que le pays soit relu : le bloc la montre aussitôt, et l'écran relit le monde.
            Fenetre.Fermer(); PartieFigee.Remettre(e, () => Images(1)); int lues = e.Partie.Version; annoncee = 7; Images(1); Assert.That(e.Temps.Pause.Geste.Nom, Is.EqualTo(BlocDuTemps.BATAILLE)); Attendre(() => e.Partie.Version > lues); Monde("rase_campagne", m => LaBataille(m)["identifiant"] = 7d); Images(); Assert.That(Fenetre.Montree, Is.EqualTo(7));
        }

        [Test] public void L_alerte_d_une_bataille_livree_ouvre_son_bilan()
        {
            foreach (var (moment, sorte, titre) in new[] { ("gagnee", "victoire", "Victoire à Chambéry"), ("perte", "defaite", "Défaite à Chambéry") }) { var e = Ecran(moment); Images(); e.Fenetre.Fermer(); Images(1); ClicSurLAlerte(sorte); Images(); Assert.That((Fenetre.Ouverte, Titre), Is.EqualTo((true, titre))); }
        }

        [Test] public void Les_affaires_et_la_page_des_armees_menent_a_leurs_batailles()
        {
            var e = Ecran("rase_campagne"); Images(); long? ouverte = null; e.Main.Bataille = id => ouverte = id; string nom = "Bataille à Chambéry"; var liste = new ListeDesAffaires(e.Cadre, e.Etat, e.Main); liste.Afficher(); Assert.That(Ligne(liste.Cadre, nom), Is.EqualTo(new[] { "Chambéry", TexteDuMonde.Nombre(1500) + " contre " + TexteDuMonde.Nombre(1400) })); Cliquer(liste.Cadre, nom); Assert.That(ouverte, Is.EqualTo(0));
            Volet Armees() { var v = new Volet(ecran.Cadre, new PagesDuPays(ecran.Etat, ecran.Main).Pages); v.Ouvrir(PagesDuPays.ARMEES); return v; } var volet = Armees(); JugesDeLEcran.Juger(volet.Cadre, IDENTIFIANTS); Assert.That(Ligne(volet.Cadre, nom), Is.EqualTo(new[] { nom, "à livrer" })); ouverte = null; Cliquer(volet.Cadre, nom); Assert.That(ouverte, Is.EqualTo(0));
            // Livrée, elle quitte les affaires et garde sa ligne à la page, avec son jour.
            Ecran("gagnee"); Images(); ecran.Main.Bataille = id => ouverte = -id; liste = new ListeDesAffaires(ecran.Cadre, ecran.Etat, ecran.Main); liste.Afficher(); Assert.That(Offerte(liste.Cadre, nom), Is.False); volet = Armees(); Assert.That(Ligne(volet.Cadre, "Victoire à Chambéry"), Is.EqualTo(new[] { "Victoire à Chambéry", MotsDuPays.Date(ecran.Etat.Bataille(0).Date, true) })); Assert.That(Bulle(volet.Cadre, "Victoire à Chambéry"), Does.Contain("Morts : 217"));
        }

        // Un seigneur que ni la carte ni le registre ne nomment porte le nom du monde ; celui qui a perdu sa place, le nom que son chef porte encore.
        [Test] public void Un_seigneur_sans_pays_se_nomme()
        {
            MaisonLue M(string nom, string chef) => new MaisonLue("plausible-1-0", nom, new SiegeDeMaison(null, null, null, null), new LieuTenu[0], new Dictionary<string, string>(), chef); Assert.That(MotsDeLaGuerre.NomDuSeigneur(M("Seigneur de Lyon", "Guilhem, seigneur de Lyon")), Is.EqualTo("Seigneur de Lyon")); Assert.That(MotsDeLaGuerre.NomDuSeigneur(M(null, "Guilhem, seigneur de Lyon")), Is.EqualTo("Seigneur de Lyon")); Assert.That(MotsDeLaGuerre.NomDuSeigneur(M(null, "Guilhem")), Is.Null); Assert.That(MotsDeLaGuerre.NomDuSeigneur(null), Is.Null);
            Ecran("prise"); Fenetre.Ouvrir(0); Image(); Assert.That(Camp("droite")[0], Is.EqualTo(EtatDuPays.SEIGNEUR_SANS_NOM), "un nom s'écrit avant d'être lu"); Images(); Assert.That(Camp("droite"), Is.EqualTo(new[] { "Seigneur de Lyon", "Guilhem", "Vaincu" }));
        }
        [TestCase("Lyon", "à Lyon")] [TestCase("Le Puy", "au Puy")] [TestCase("Les Baux", "aux Baux")] [TestCase("Campagne de Chambéry, au nord-est", "dans la campagne de Chambéry, au nord-est")] public void Un_lieu_se_dit_en_francais(string lieu, string dit) => Assert.That(MotsDeLaGuerre.A(lieu), Is.EqualTo(dit));

        // --- Qui commande --------------------------------------------------------------------------------------------------------------------------

        // Le monde sait que le joueur mène ses batailles dès qu'il a confirmé sa maison : une fois, et de nouveau quand le choix change ou que le monde revient en arrière.
        [Test] public void Le_monde_sait_une_fois_que_le_joueur_mene_ses_batailles()
        {
            Ecran("travaux"); Images(20); Assert.That(commandements, Is.EqualTo(new[] { "commander_ses_batailles vrai" })); Assert.That(demandes, Is.Empty, "il passe devant un ordre du joueur"); Assert.That(ecran.Main.Depot.Dit, Is.Null, "il s'annonce au joueur");
            ecran.Fenetre.Fermer(); ecran.Menu.Ouvrir(); JugesDeLEcran.Juger(ecran.Menu.Cadre, IDENTIFIANTS); Cliquer(ecran.Menu.Cadre, MenuDuJeu.MES_BATAILLES); Assert.That(CommandementDesBatailles.Mener, Is.False); Images(20); Assert.That(commandements, Is.EqualTo(new[] { "commander_ses_batailles vrai", "commander_ses_batailles faux" })); Cliquer(ecran.Menu.Cadre, MenuDuJeu.MES_BATAILLES); Assert.That(CommandementDesBatailles.Mener, Is.True);
            // Le choix vaut pour l'écran suivant.
            CommandementDesBatailles.Mener = false; commandements.Clear(); Ecran("travaux"); Images(20); Assert.That(commandements, Is.EqualTo(new[] { "commander_ses_batailles faux" }));
        }
        [Test] public void Le_commandement_se_redit_quand_il_le_faut()
        {
            var dits = new List<string>(); var recu = RecuIntention.AccepteeAu(1); var c = new CommandementDesBatailles(json => { lock (dits) dits.Add(json); return recu; }); double t = 0; int Faire(string maison, long tick) { for (int i = 0; i < 12; i++) { c.Pas(maison, tick, t); Thread.Sleep(2); } PartieFigee.Attendre(() => { c.Pas(maison, tick, t); return !c.EnVol; }); return dits.Count; }
            Assert.That(Faire(null, 5), Is.Zero, "sans maison confirmée, rien ne part"); Assert.That(Faire(SAVOIE, 5), Is.EqualTo(1)); Assert.That(Faire(SAVOIE, 6), Is.EqualTo(1), "il se redit chaque jour"); Assert.That(Faire(SAVOIE, 2), Is.EqualTo(2), "le monde revenu en arrière l'a oublié"); Assert.That(Faire(FRANCE, 2), Is.EqualTo(3)); Assert.That(dits.Last(), Does.Contain(FRANCE));
            // Refusé, ou sans réponse, il attend un peu et repart.
            recu = RecuIntention.Absente("muet"); CommandementDesBatailles.Mener = false; Assert.That(Faire(FRANCE, 3), Is.EqualTo(4)); Assert.That(Faire(FRANCE, 3), Is.EqualTo(4), "il se redemande sans cesse"); t += CommandementDesBatailles.REPRISE_S; recu = RecuIntention.AccepteeAu(1); Assert.That(Faire(FRANCE, 3), Is.EqualTo(5)); t += 60; Assert.That(Faire(FRANCE, 3), Is.EqualTo(5)); Assert.That(dits.Last(), Does.Contain("\"valeur\":false"));
        }

        // Une lecture à la fois, gardée ; ce qu'on savait hier se lit tant que le neuf n'est pas revenu ; une lecture manquée se redemande plus tard.
        [Test] public void Ce_qu_un_ecran_demande_se_lit_une_fois_et_se_garde()
        {
            var lues = new List<long>(); bool muet = false; int ensemble = 0, auPlus = 0; var l = new LecturesGardees<long, string>(id => { auPlus = Math.Max(auPlus, Interlocked.Increment(ref ensemble)); Thread.Sleep(3); lock (lues) lues.Add(id); Interlocked.Decrement(ref ensemble); return muet ? Lecture<string>.Absent("muet") : Lecture<string>.De("n° " + id + " lu " + lues.Count); }); double t = 0; void Tourner() { l.Pas(t); PartieFigee.Attendre(() => { l.Pas(t); return !l.EnVol; }); }
            Assert.That(l.De(1), Is.Null); Assert.That(l.De(2), Is.Null); Assert.That(l.De(1), Is.Null); Tourner(); Assert.That((l.De(1), l.De(2), l.Version, auPlus), Is.EqualTo(("n° 1 lu 1", "n° 2 lu 2", 2, 1))); Assert.That(lues, Is.EqualTo(new[] { 1L, 2L })); Tourner(); Assert.That(lues.Count, Is.EqualTo(2), "ce qui est lu se relit");
            Assert.That(l.De(1, 8), Is.EqualTo("n° 1 lu 1"), "ce qu'on savait s'efface"); Tourner(); Assert.That(l.De(1, 8), Is.EqualTo("n° 1 lu 3")); muet = true; Assert.That(l.De(3), Is.Null); Tourner(); Assert.That((l.De(3), lues.Count), Is.EqualTo(((string)null, 4))); Tourner(); Assert.That(lues.Count, Is.EqualTo(4), "une lecture manquée se redemande sans cesse"); muet = false; t += LecturesGardees<long, string>.REPRISE_S; Tourner(); Assert.That(l.De(3), Is.EqualTo("n° 3 lu 5"));
        }
    }
}
