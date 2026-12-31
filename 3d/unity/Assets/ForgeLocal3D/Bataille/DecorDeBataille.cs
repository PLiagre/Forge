using System;
using System.Collections;
using System.Collections.Generic;
using Forge.Montagne;
using Forge.Pont;
using UnityEngine;

namespace Forge.Bataille
{
    // Ce dans quoi une bataille se livre : un champ, ou une ville qu'on assiège. Il se dresse d'après ce que le monde en sert, donne aux hommes ce qu'ils foulent, et montre ce que le
    // monde dit de la place à chaque pas. Il ne décide ni d'une brèche, ni d'un feu.
    public abstract class DecorDeBataille : MonoBehaviour
    {
        public VilleDeMontagne Ville { get; protected set; }    // ce dont il est fait, et de quoi en dresser davantage
        public Saison Saison { get; protected set; }
        public bool Pret { get; protected set; }
        public string Absence { get; protected set; }           // pourquoi il ne se dresse pas ; nul tant qu'il se dresse
        public PlaceDeCombat Place { get; protected set; }      // nulle en rase campagne
        public Color Assaillant { get; set; } = ArmeesDeBataille.GUEULES; // la couleur que portent les tentes de qui assiège
        public virtual SiegeDevantLaCite Siege => null;         // ses machines et son camp ; nuls en rase campagne
        public abstract Relief Relief { get; }                  // ce que les hommes ont sous les pieds ; il ne sert plus après lui
        public abstract float Hauteur(float x, float z);        // l'altitude du sol
        public virtual float Faite(float x, float z) => Hauteur(x, z); // celle du plus haut de ce qui se dresse là

        // Dresse le décor de cette bataille, une image après l'autre : la fenêtre ne se fige pas. `port` : le service du monde, pour qui a besoin d'en lire davantage.
        public abstract IEnumerator Batir(VilleDeMontagne ville, BatailleLue b, int port);

        // On entre dans la bataille à ce pas : ce qui en est tombé l'est déjà, et les maisons de ces lots brûlent.
        public virtual void Reprendre(EtatDePlace etat, IEnumerable<int> brulees) { }
        // Ce que le monde dit de la place au bout de cet intervalle, et les maisons qui y ont pris feu : ce qui cède, cède sous nos yeux.
        public virtual void Abimer(EtatDePlace etat, IEnumerable<int> brulees) { }

        // Un pan vient de céder sous nos yeux ; et le pan de ce rang, nul s'il n'est pas dressé.
        public Action<PanDeMur> Tombe = _ => { };
        public virtual PanDeMur Pan(int rang) => null;

        protected GameObject Enfant(string nom) { var go = new GameObject(nom); go.transform.SetParent(transform, false); return go; }
    }
}
