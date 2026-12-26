# vendor/three.min.js

three.js 0.188.0 (MIT, bkz. `three.LICENSE.txt`); yalnız 3D Çalışma Masası'nın kullandığı parçalar. İnternet/CDN gerekmez. Yeniden üretmek için `entry.js` olarak:

```js
export {Scene,PerspectiveCamera,WebGLRenderer,Group,Mesh,InstancedMesh,Object3D,Matrix4,Vector2,Vector3,Quaternion,Euler,Color,Raycaster,CanvasTexture,RepeatWrapping,SRGBColorSpace,ACESFilmicToneMapping,PCFSoftShadowMap,PMREMGenerator,Fog,MeshStandardMaterial,MeshPhysicalMaterial,MeshBasicMaterial,BoxGeometry,PlaneGeometry,CylinderGeometry,SphereGeometry,CapsuleGeometry,TorusGeometry,LatheGeometry,ConeGeometry,CircleGeometry,TubeGeometry,CatmullRomCurve3,BufferGeometry,Float32BufferAttribute,DirectionalLight,SpotLight,HemisphereLight,PointLight,AdditiveBlending,DoubleSide,HalfFloatType,WebGLRenderTarget,MathUtils} from 'three';
export {OrbitControls} from 'three/examples/jsm/controls/OrbitControls.js';
export {RoundedBoxGeometry} from 'three/examples/jsm/geometries/RoundedBoxGeometry.js';
export {RoomEnvironment} from 'three/examples/jsm/environments/RoomEnvironment.js';
export {mergeGeometries} from 'three/examples/jsm/utils/BufferGeometryUtils.js';
export {EffectComposer} from 'three/examples/jsm/postprocessing/EffectComposer.js';
export {RenderPass} from 'three/examples/jsm/postprocessing/RenderPass.js';
export {UnrealBloomPass} from 'three/examples/jsm/postprocessing/UnrealBloomPass.js';
export {OutputPass} from 'three/examples/jsm/postprocessing/OutputPass.js';
```

```
npm i three@0.188.0 esbuild
npx esbuild entry.js --bundle --minify --format=esm --outfile=three.min.js
```
