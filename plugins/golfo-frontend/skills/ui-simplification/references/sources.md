# Fuentes

Investigación usada para los criterios de esta skill (noviembre de 2026). Los modelos de HCI (KLM, Fitts, Hick-Hyman, ley de dirección) y las pautas de W3C y de los design systems pesan más que los artículos de práctica; las cifras (segundos por operador, cantidad de opciones, tamaños) son puntos de partida para comparar variantes, no reglas absolutas.

## Costo de interacción y heurísticas

- [NN/g: What Is Interaction Cost?](https://www.nngroup.com/articles/interaction-cost-definition/): el esfuerzo mental y físico que el usuario gasta para lograr su objetivo; leer, scrollear, buscar y entender suman costo.
- [NN/g: 10 Usability Heuristics](https://www.nngroup.com/articles/ten-usability-heuristics/): «Flexibilidad y eficiencia de uso» (aceleradores invisibles para el novato que aceleran al experto) y «Reconocer antes que recordar».

## Modelos de tiempo

- [Keystroke-Level Model](https://en.wikipedia.org/wiki/Keystroke-level_model) (Card, Moran y Newell, 1980) y el [resumen de la Universidad de Maryland](https://www.cs.umd.edu/~golbeck/INST631/KSM.pdf): operadores K (0,12–1,2 s; 0,28 recomendado por Kieras), P (1,1 s), H (0,4 s), M (1,35 s) y R.
- [NN/g: Fitts's Law and Its Applications in UX](https://www.nngroup.com/articles/fitts-law/): tamaño y distancia del objetivo, bordes de pantalla como objetivos infinitos.
- [Smashing Magazine: Fitts' Law in the Touch Era](https://www.smashingmagazine.com/2022/02/fitts-law-touch-era/): en táctil los bordes del viewport no son bordes de pantalla; medir desde el dedo.
- Hick-Hyman (tiempo de decisión logarítmico en la cantidad de opciones) y Accot y Zhai, «Beyond Fitts' Law: Models for Trajectory-Based HCI Tasks» (1997), para la ley de dirección en menús en cascada.

## Contenedores

- [NN/g: Modal & Nonmodal Dialogs](https://www.nngroup.com/articles/modal-nonmodal-dialog/): los modales sacan al usuario de su tarea; reservarlos para advertencias que evitan errores críticos o datos imprescindibles para seguir.
- [Apple HIG: Popovers](https://developer.apple.com/design/human-interface-guidelines/popovers): poca información o funcionalidad, flecha hacia el elemento que lo abrió sin taparlo, no para advertencias, no apilar, hoja en lugar de popover en tamaños compactos.
- [Chrome for Developers: dialog y popover](https://developer.chrome.com/docs/modern-web-guidance/guides/ui-components/dialog) y [web.dev: dialog y popover](https://web.dev/patterns/components/dialog): `popover` para menús, desplegables y paneles no modales con cierre liviano; `<dialog>` modal cuando hay que responder.
- [Hidde de Vries: Dialogs and popovers seem similar. How are they different?](https://hidde.blog/dialog-modal-popover-differences/): modalidad, cierre liviano y foco.
- [Smashing Magazine: Modal vs. Separate Page, UX Decision Tree](https://www.smashingmagazine.com/2026/03/modal-separate-page-ux-decision-tree/).

## Alta inline desde el selector

- [Pluma (Customer.io): Combobox with Add New](https://pluma.customer.io/patterns/combobox-with-add-new): opción «+ Crear» al final de la lista cuando lo escrito no coincide, que crea, agrega y selecciona.
- [Primer: SelectPanel](https://primer.style/product/components/select-panel): conservar la selección mientras se cargan opciones y el error de búsqueda junto al campo.
- Casos reales de esta skill: el alta de categoría y proveedor de un gestor de stock (botón junto al selector con borrador conservado, después acción dentro del desplegable, después «Crear «texto»» desde la búsqueda) y la duración de un editor de guiones (de hoja lejana a popover anclado).

## Atajos, command palette y buscadores

- [W3C: Understanding SC 2.1.4 Character Key Shortcuts](https://www.w3.org/WAI/WCAG21/Understanding/character-key-shortcuts): los atajos de una tecla (o de teclas sucesivas sin modificador) deben poder apagarse, reasignarse o activarse solo con el foco; chocan con el control por voz y con los toques accidentales.
- [W3C: Understanding SC 2.5.8 Target Size (Minimum)](https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html): 24 × 24 px CSS como mínimo (AA); 44 × 44 en 2.5.5 (AAA).
- [Superhuman: How to build a remarkable command palette](https://blog.superhuman.com/how-to-build-a-remarkable-command-palette/): un único lugar para todos los comandos, que además enseña sus atajos.
- [SAP BTP Design System: Command Palette](https://www.sap.com/design-system/btp/components/components/command-palette/usage) y [Chameleon: Cmd+K search](https://www.chameleon.io/patterns/cmd-k-search): búsqueda global y navegación rápida para usuarios recurrentes; no reemplaza la búsqueda local de una página.
- [Maggie Appleton: Command bar](https://maggieappleton.com/command-bar): el patrón y sus atajos alternativos.
- [MacStories: Command-K bars as a modern interface pattern](https://www.macstories.net/linked/command-k-bars-as-a-modern-interface-pattern/).
