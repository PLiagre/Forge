using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Interface;
using Forge.Interface.Editor;
using Forge.Pont;
using UnityEngine;

namespace Forge.Montagne
{
    // La galerie de la ville : ses pages, remplies des réponses figées de Chambéry, puis l'écran entier. Elle se photographie comme celle du cabinet, sans jouer, sans service et sans décor.
    // Unity -batchmode -executeMethod Forge.Montagne.GalerieDeLaVille.Photographier -forgeSortie <dossier absolu> [-forgeSeulement <nom>] [-forgeFond <image de la ville>]
    public static class GalerieDeLaVille
    {
        const int PAR_PLANCHE = 4, PAS = 478;
        static readonly Dictionary<string, Action<RectTransform>> Planches = new Dictionary<string, Action<RectTransform>>
        {
            { "ville-ecran", LEcran }, { "ville-pages-1", t => LesPages(t, 0) }, { "ville-pages-2", t => LesPages(t, 1) }, { "ville-pages-3", t => LesPages(t, 2) }, { "ville-pages-4", t => LesPages(t, 3) }, { "ville-choix-1", t => LesChoix(t, 0) }, { "ville-choix-2", t => LesChoix(t, 1) }, { "ville-choix-3", t => LesChoix(t, 2) }, { "ville-choix-4", t => LesChoix(t, 3) }, { "ville-choix-5", t => LesChoix(t, 4) },
        };
        public static void Photographier() => GalerieDuCabinet.Photographier(Planches);

        // Chaque onglet du rail, dans l'ordre.
        public static IEnumerable<(string page, string onglet)> Onglets => new PagesDeLaVille(new EtatDeLaVille(), new MainDansLaVille()).Pages.SelectMany(p => p.Onglets.Select(o => (p.Nom, o.Nom)));
        // Ce que le joueur peut choisir : son nom, l'état qui le choisit, l'onglet où il se lit.
        public static readonly (string nom, Func<EtatDeLaVille> etat, string onglet)[] CHOIX =
        {
            ("une parcelle", () => VilleFigee.Choisir("accepte"), PagesDeLaVille.TRAVAUX), ("un atelier à bâtir", () => VilleFigee.Choisir("atelier"), PagesDeLaVille.TRAVAUX), ("un puits", () => VilleFigee.Choisir("puits"), PagesDeLaVille.TRAVAUX), ("une ruine", () => VilleFigee.Choisir("ruine"), PagesDeLaVille.TRAVAUX),
            ("une maison à aménager", () => VilleFigee.Choisir("amenagement"), PagesDeLaVille.TRAVAUX), ("un grenier trop court", () => VilleFigee.Choisir("sans_grain"), PagesDeLaVille.TRAVAUX), ("les murs", () => VilleFigee.Choisir("ouvrage"), PagesDeLaVille.TRAVAUX), ("un chantier", () => { var v = VilleFigee.Etat(); v.Viser((ClientCite.MAISON, v.Cite.Chantiers[0].Lot)); return v; }, PagesDeLaVille.TRAVAUX),
            ("le château en chantier", () => { var v = VilleFigee.Etat(); v.Viser((ClientCite.FORTERESSE, -1)); return v; }, PagesDeLaVille.TRAVAUX), ("un chantier arrêté", () => { var v = VilleFigee.Etat(); v.Cite.Chantiers[2].Arret = "sans_grain"; v.Cite.Chantiers[2].Bras = 0; v.Viser((ClientCite.MAISON, v.Cite.Chantiers[2].Lot)); return v; }, PagesDeLaVille.TRAVAUX),
            ("un ordre donné", () => { var v = VilleFigee.Etat(); v.Suspendu = true; v.Viser(v.Cite.Promis[0]); return v; }, PagesDeLaVille.TRAVAUX), ("ses habitants", () => { var v = VilleFigee.Etat(); v.Viser((ClientCite.MAISON, VilleFigee.Forge(v))); return v; }, PagesDeLaVille.HABITANTS),
            ("sa place", () => VilleFigee.Choisir("amenagement"), PagesDeLaVille.PLACE), ("la place d'un puits", () => VilleFigee.Choisir("puits"), PagesDeLaVille.PLACE), ("un passant", () => { var v = VilleFigee.Etat(); v.Suivre(VilleFigee.Passant(v)); return v; }, PagesDeLaVille.PASSANT), ("un devis en chemin", () => { var v = VilleFigee.Choisir("atelier"); v.Devis = null; return v; }, PagesDeLaVille.TRAVAUX),
            ("des murs à réparer", () => { var v = VilleFigee.Choisir("reparation"); v.Cite.Chantiers.RemoveAll(c => c.Ouvrage == ClientCite.REPARATION); return v; }, PagesDeLaVille.TRAVAUX), ("des murs qu'on répare", () => VilleFigee.Choisir("reparation"), PagesDeLaVille.TRAVAUX),
        };

        static void LesPages(RectTransform toile, int planche)
        {
            GalerieDuCabinet.Fond(toile); var tous = Onglets.Skip(planche * PAR_PLANCHE).Take(PAR_PLANCHE).ToList(); for (int i = 0; i < tous.Count; i++) { var etat = VilleFigee.Etat(); etat.Jugee = VilleFigee.Forge(etat); Montrer(toile, i, etat, p => p.Pages.First(x => x.Nom == tous[i].page), tous[i].onglet); }
        }
        static void LesChoix(RectTransform toile, int planche)
        {
            GalerieDuCabinet.Fond(toile); int i = 0; foreach (var (_, etat, onglet) in CHOIX.Skip(planche * PAR_PLANCHE).Take(PAR_PLANCHE)) Montrer(toile, i++, etat(), p => p.Choisie, onglet);
        }
        static void Montrer(RectTransform toile, int rang, EtatDeLaVille etat, Func<PagesDeLaVille, Page> laquelle, string onglet)
        {
            var page = laquelle(new PagesDeLaVille(etat, new MainDansLaVille())); var volet = new Volet(SocleInterface.Cadre(toile, page.Nom, rang * PAS, 0, PAS - 8, toile.rect.height), new[] { page }); volet.Montrer(page); volet.Choisir(page.Onglets.ToList().FindIndex(o => o.Nom == onglet)); volet.Afficher();
        }

        // La ville au jeu : l'écran du pays, le rail aux deux groupes, la page d'une forge à bâtir, les affaires, la barre de la ville, et deux points d'eau.
        static void LEcran(RectTransform toile)
        {
            var ecran = GalerieDuCabinet.Poser(toile, PartieFigee.Lire(PartieFigee.Lecture(null, null, PartieFigee.Flux)), .1); ecran.Afficher(PartieFigee.Carte(), PartieFigee.Armees()); ecran.Fenetre.Fermer(); var etat = VilleFigee.Choisir("atelier"); var pages = new PagesDeLaVille(etat, new MainDansLaVille());
            var volet = new Volet(ecran.Cadre, new PagesDuPays(ecran.Etat, ecran.Main).Pages, pages.Pages); volet.Montrer(pages.Choisie); volet.Afficher(); new ListeDesAffaires(ecran.Cadre, ecran.Etat, ecran.Main).Afficher(); new BarreDeLaCite(ecran.Cadre, () => { }, () => { }, () => { }, () => { }, () => { }).Afficher(etat.Cite.Nom, true, false, false);
            float x = 60; foreach (var p in etat.Plan.Points.Take(3)) { var plaque = new EtiquetteDeLieu(ecran.Cadre, SignesDeLaVille.EAU, p.Nom, p.Mot + ", " + MotsDuLivre.Compter(p.Habitants, "habitant", "habitants"), SocleInterface.TeintesDuPlan[p.Classe]); var pied = new Vector2(x, -160); plaque.Placer(pied, new Rect(pied + new Vector2(-plaque.Taille.x / 2, 30), plaque.Taille)); x += 270; }
        }
    }
}
