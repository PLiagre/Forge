using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading;
using Forge.Pont;
using UnityEngine;

namespace Forge.Interface.Editor
{
    // La galerie de la guerre : la rencontre et son bilan, le temps qu'une bataille arrête, l'armée qui assiège et la place assiégée, dans les cas que le service a rendus. Elle se photographie comme celle du cabinet.
    // Unity -batchmode -executeMethod Forge.Interface.Editor.GalerieDesBatailles.Photographier -forgeSortie <dossier absolu> [-forgeSeulement <nom>] [-forgeFond <image de carte>]
    public static class GalerieDesBatailles
    {
        static readonly Color DU_PAYS = new Color(.56f, .53f, .72f);
        static readonly Dictionary<string, Action<RectTransform>> Planches = new Dictionary<string, Action<RectTransform>>
        {
            { "rencontre", t => LaBataille(t, "rase_campagne") }, { "rencontre-place", t => LaBataille(t, "place") }, { "rencontre-defense", LaPlaceDefendue },
            { "rencontre-reprise", t => LaBataille(t, "rase_campagne", 2, Engager) }, { "rencontre-en-personne", t => LaBataille(t, "rase_campagne", 2, m => EnPersonne(m, null)) }, { "bilan-chef-blesse", t => LaBataille(t, "gagnee", 2, m => EnPersonne(m, ChefDeCamp.BLESSE)) },
            { "bilan-gagnee", t => LaBataille(t, "gagnee") }, { "bilan-perdue", t => LaBataille(t, "perdue") }, { "bilan-prise", t => LaBataille(t, "prise") }, { "bilan-perte", t => LaBataille(t, "perte") },
            { "temps-arrete", LeTempsArrete }, { "siege-armee", LArmeeQuiAssiege }, { "siege-ordres", LesOrdresDUnSiege }, { "place-assiegee", LaPlaceAssiegee },
        };
        public static void Photographier() => GalerieDuCabinet.Photographier(Planches);

        // L'écran du pays à ce moment, sa bataille ouverte, une fois lu ce que le monde en dit.
        static EcranDuPays LaBataille(RectTransform toile, string moment, double vitesse = 2, Action<Dictionary<string, object>> changer = null)
        {
            var ecran = Poser(toile, moment, vitesse, changer); ecran.Bataille.Ouvrir(ecran.Etat.Batailles.First().Identifiant); Attendre(ecran, moment); return ecran;
        }
        static EcranDuPays Poser(RectTransform toile, string moment, double vitesse, Action<Dictionary<string, object>> changer = null) { var ecran = GalerieDuCabinet.Poser(toile, PartieFigee.Lire(BatailleFigee.Partie(moment, changer)), vitesse); ecran.Etat.Lire(ecran.Partie, PartieFigee.Carte(), BatailleFigee.Armees(moment)); return ecran; }
        static FicheDArmee LArmee(RectTransform toile, EtatDuPays etat, MainDuJoueur main) { var fiche = new FicheDArmee(toile, etat, main, (maison, cellule) => PartieFigee.Ordres()); fiche.Choisir(etat.Ordres.Armees.First().Identifiant); fiche.Afficher(); return fiche; }
        // L'infobulle d'une commande, à côté d'elle.
        static void Dire(EcranDuPays ecran, Transform racine, string commande, Vector2 ou) => Infobulle.Montrer(ecran.Toile, racine.GetComponentsInChildren<Infobulle>().First(i => i.name == commande).Contenu, ou);

        // Engagée sur le champ, puis laissée là.
        static void Engager(Dictionary<string, object> moment) { var b = (Dictionary<string, object>)((List<object>)((Dictionary<string, object>)moment["guerres"])["batailles"])[0]; b["etat"] = EngagementLu.EN_COURS; b.Remove("se_derober"); }
        // Le comte de Savoie se bat à la tête de ses hommes ; ce que la bataille lui a fait, quand elle est finie.
        static void EnPersonne(Dictionary<string, object> moment, string sort)
        {
            var b = (Dictionary<string, object>)((List<object>)((Dictionary<string, object>)moment["guerres"])["batailles"])[0]; var camp = ((List<object>)b["camps"]).Cast<Dictionary<string, object>>().Single(c => (string)c["maison"] == PartieFigee.SAVOIE); var chef = (Dictionary<string, object>)camp["chef"]; chef["presence"] = true; chef["sort"] = sort;
        }
        // On assaille la ville du joueur : il ne peut pas s'y dérober, et l'infobulle dit pourquoi.
        static void LaPlaceDefendue(RectTransform toile) { var ecran = LaBataille(toile, "defense"); Dire(ecran, ecran.Bataille.Cadre, FenetreDeBataille.SE_DEROBER, new Vector2(1350, 420)); }

        // Une bataille attend, sa fenêtre fermée : le bloc du temps, l'alerte, la liste des affaires et l'armée qui doit la livrer y ramènent.
        static void LeTempsArrete(RectTransform toile)
        {
            var ecran = LaBataille(toile, "rase_campagne"); ecran.Bataille.Fermer(); new Volet(ecran.Cadre, new PagesDuPays(ecran.Etat, ecran.Main).Pages).Ouvrir(PagesDuPays.ARMEES); new ListeDesAffaires(ecran.Cadre, ecran.Etat, ecran.Main).Afficher(); LArmee(ecran.Cadre, ecran.Etat, ecran.Main); Dire(ecran, ecran.Temps.Cadre, BlocDuTemps.BATAILLE, new Vector2(1330, 1010));
        }

        // Une armée devant Lyon : ce qui défend la place, ce qu'elle bâtit, et l'assaut.
        static void LArmeeQuiAssiege(RectTransform toile)
        {
            var ecran = Poser(toile, "travaux", 2); Attendre(ecran, "travaux"); ecran.Fenetre.Fermer(); new Volet(ecran.Cadre, new PagesDuPays(ecran.Etat, ecran.Main).Pages).Ouvrir(PagesDuPays.ARMEES); new ListeDesAffaires(ecran.Cadre, ecran.Etat, ecran.Main).Afficher(0); var fiche = LArmee(ecran.Cadre, ecran.Etat, ecran.Main); Dire(ecran, fiche.Cadre, FicheDArmee.AVIS, new Vector2(1240, 240));
        }

        // La même fiche aux autres jours d'un siège : l'assaut possible, ordonné, refusé parce que les hommes se relèvent du dernier, et livré.
        static void LesOrdresDUnSiege(RectTransform toile)
        {
            GalerieDuCabinet.Fond(toile); string[] moments = { "siege", "ordre_d_assaut", "repoussee", "place" }; for (int i = 0; i < moments.Length; i++)
            {
                var ecran = Poser(toile, moments[i], 0); Attendre(ecran, moments[i]); ecran.Cadre.gameObject.SetActive(false); var coin = SocleInterface.Cadre(toile, moments[i], i % 2 * 620 - 118, 120 + i / 2 * 300, 560, 260); LArmee(coin, ecran.Etat, ecran.Main);
            }
        }

        // Chambéry assiégée : sa province, avec les murs à relever.
        static void LaPlaceAssiegee(RectTransform toile)
        {
            var ecran = Poser(toile, "assiegee", 2); Attendre(ecran, "assiegee"); ecran.Fenetre.Fermer(); var lecture = new LectureDeProvince((c, m) => PartieFigee.Province("chambery")); lecture.Choisir(PartieFigee.CHAMBERY); PartieFigee.Attendre(() => { lecture.Pas(PartieFigee.SAVOIE, 0); return lecture.Montree != null; });
            var page = new PageDeProvince(ecran.Etat, ecran.Main, lecture, _ => "montagne", _ => DU_PAYS).Page; var volet = new Volet(ecran.Cadre, new[] { page }); for (int i = 0; i < 20; i++) { ecran.Lire(1 + .01 * i); ecran.Afficher(ecran.Etat.Carte, ecran.Etat.Armees, DU_PAYS); volet.Montrer(page); volet.Recrire(); volet.Afficher(); Thread.Sleep(5); }
            new ListeDesAffaires(ecran.Cadre, ecran.Etat, ecran.Main).Afficher(); Dire(ecran, volet.Cadre, PageDeProvince.REPARER, new Vector2(480, 720));
        }

        // Quelques images, le temps que les lectures demandées par l'écran reviennent.
        static void Attendre(EcranDuPays ecran, string moment) { var carte = PartieFigee.Carte(); var armees = BatailleFigee.Armees(moment); for (int i = 0; i < 40; i++) { ecran.Lire(.001 * i); ecran.Afficher(carte, armees, DU_PAYS); Thread.Sleep(5); } }
    }
}
