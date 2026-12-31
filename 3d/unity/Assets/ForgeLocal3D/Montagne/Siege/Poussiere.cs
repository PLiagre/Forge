using System.Runtime.InteropServices;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.Rendering;
using Random = Unity.Mathematics.Random;

namespace Forge.Montagne
{
    // Ce qu'un choc ou une foule lève : de la terre, de la neige, le mortier d'un mur. Des bouffées que le vent emporte, rangées dans un anneau ; leur vie est au shader.
    public sealed class Poussiere : DessinSansObjet
    {
        [StructLayout(LayoutKind.Sequential)] struct Bouffee { public float4 ou, elan, sorte; } // où et quand elle naît ; sa course et sa grosseur ; ce qu'elle dure, son épaisseur, sa blancheur, un hasard
        const int TOUTES = 6144; static readonly int LISTE = Shader.PropertyToID("_BouffeesLevees"), INSTANT = Shader.PropertyToID("_InstantDesBouffees");
        Material materiau; GraphicsBuffer tampon; MaterialPropertyBlock bloc; readonly Bouffee[] liste = new Bouffee[TOUTES]; int suivant, premierNeuf, neufs, nombre; Random alea = new Random(43);

        public double Instant { get; set; } // l'heure qu'il est, à l'horloge de ce qui la lève

        public void Preparer(Shader shader) { Rendre(); materiau = Matiere(shader, "Poussière"); tampon = new GraphicsBuffer(GraphicsBuffer.Target.Structured, TOUTES, Marshal.SizeOf<Bouffee>()); bloc = new MaterialPropertyBlock(); Oublier(); }

        // `blancheur` : 0, de la terre ; 1, de la neige ; entre les deux, du mortier.
        public void Souffler(float3 ou, float3 elan, float taille, float vie, float epaisseur, float blancheur, double temps)
        {
            liste[suivant] = new Bouffee { ou = new float4(ou, (float)temps), elan = new float4(elan, taille), sorte = new float4(vie, epaisseur, blancheur, alea.NextFloat()) }; if (neufs == 0) premierNeuf = suivant; suivant = (suivant + 1) % TOUTES; neufs = math.min(neufs + 1, TOUTES); nombre = math.min(nombre + 1, TOUTES);
        }
        public void Oublier() { suivant = neufs = nombre = premierNeuf = 0; }

        protected override void Dessiner(Camera camera)
        {
            if (nombre == 0 || materiau == null) return;
            if (neufs > 0) { int bout = math.min(neufs, TOUTES - premierNeuf); tampon.SetData(liste, premierNeuf, premierNeuf, bout); if (bout < neufs) tampon.SetData(liste, 0, 0, neufs - bout); neufs = 0; }
            bloc.SetBuffer(LISTE, tampon); bloc.SetFloat(INSTANT, (float)Instant); Graphics.RenderPrimitives(new RenderParams(materiau) { worldBounds = PARTOUT, matProps = bloc, camera = camera, shadowCastingMode = ShadowCastingMode.Off, receiveShadows = false, layer = gameObject.layer }, MeshTopology.Triangles, 6, nombre);
        }
        void Rendre() { tampon?.Dispose(); tampon = null; if (materiau != null) Destroy(materiau); }
        void OnDestroy() => Rendre();
    }
}
