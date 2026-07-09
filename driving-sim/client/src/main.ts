// Entry point: connect, build the world from the welcome message, then
// render interpolated server state every animation frame.

import * as THREE from 'three'
import { PedPool, PlayerPool, TrafficPool } from './actors'
import { EngineAudio } from './audio'
import { Hud } from './hud'
import { Input } from './input'
import { Minimap } from './minimap'
import { Connection } from './net'
import { Scenery } from './scene'
import type { PlayerState, Welcome } from './types'

const hud = new Hud()
const audio = new EngineAudio()

const overlay = document.getElementById('overlay')!
overlay.addEventListener('click', () => {
  overlay.classList.add('hidden')
  audio.start()
})

const wsProto = location.protocol === 'https:' ? 'wss' : 'ws'
const conn = new Connection(`${wsProto}://${location.host}/ws`)
conn.onClose = () => hud.setStatus('disconnected — refresh to rejoin')
conn.onWelcome = (welcome) => start(welcome)

function start(welcome: Welcome): void {
  hud.setStatus(`connected — player ${welcome.playerId}`)

  const renderer = new THREE.WebGLRenderer({ antialias: true })
  renderer.setSize(innerWidth, innerHeight)
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2))
  renderer.shadowMap.enabled = true
  renderer.shadowMap.type = THREE.PCFSoftShadowMap
  document.body.appendChild(renderer.domElement)

  const scene = new THREE.Scene()
  scene.background = new THREE.Color(0x9ec8e8)
  scene.fog = new THREE.Fog(0x9ec8e8, 180, 460)

  scene.add(new THREE.HemisphereLight(0xcfe8ff, 0x5a6b4f, 1.0))
  const sun = new THREE.DirectionalLight(0xfff2df, 2.2)
  sun.castShadow = true
  sun.shadow.mapSize.set(2048, 2048)
  sun.shadow.camera.left = sun.shadow.camera.bottom = -80
  sun.shadow.camera.right = sun.shadow.camera.top = 80
  sun.shadow.camera.near = 1
  sun.shadow.camera.far = 300
  scene.add(sun, sun.target)

  const scenery = new Scenery(scene, welcome.city)
  const traffic = new TrafficPool(scene, welcome.trafficColors)
  const peds = new PedPool(scene, welcome.pedCount, scenery)
  const players = new PlayerPool(scene, scenery, welcome.playerId)
  const minimap = new Minimap(welcome.city)

  const camera = new THREE.PerspectiveCamera(70, innerWidth / innerHeight, 0.1, 900)
  camera.position.set(0, 60, 60)
  let chaseCam = true
  const camPos = new THREE.Vector3(0, 30, 30)

  const input = new Input(conn)
  input.onCamera = () => { chaseCam = !chaseCam }
  input.onHorn = () => audio.horn()

  addEventListener('resize', () => {
    camera.aspect = innerWidth / innerHeight
    camera.updateProjectionMatrix()
    renderer.setSize(innerWidth, innerHeight)
  })

  let lastFrame = performance.now()

  function frame(): void {
    requestAnimationFrame(frame)
    const nowMs = performance.now()
    const dt = Math.min(0.05, (nowMs - lastFrame) / 1000)
    lastFrame = nowMs

    const state = conn.state()
    if (!state) {
      renderer.render(scene, camera)
      return
    }

    scenery.updateLights(state.simTime)
    traffic.update(state.traffic)
    peds.update(state.peds, dt)

    const own = conn.own(welcome.playerId)
    players.update(state.players, own, input.state.back, dt)
    minimap.update(state, welcome.playerId, own)

    const me = own ?? state.players.find((p) => p.id === welcome.playerId) ?? null
    if (me) {
      followCamera(me, dt)
      const speed = Math.hypot(me.vx, me.vz)
      const reversing = forwardSpeed(me) < -0.3
      hud.update(speed, reversing, me.incidents, state.players.length, me.hit)
      audio.update(speed, input.state.forward)
    }
    renderer.render(scene, camera)
  }

  function forwardSpeed(p: PlayerState): number {
    return p.vx * Math.cos(p.heading) + p.vz * Math.sin(p.heading)
  }

  function followCamera(me: PlayerState, dt: number): void {
    const speed = Math.hypot(me.vx, me.vz)
    const fx = Math.cos(me.heading)
    const fz = Math.sin(me.heading)
    const target = chaseCam
      ? new THREE.Vector3(me.x - fx * (8.5 + speed * 0.1), 3.6 + speed * 0.05,
                          me.z - fz * (8.5 + speed * 0.1))
      : new THREE.Vector3(me.x, 90, me.z + 0.1)
    camPos.lerp(target, Math.min(1, (chaseCam ? 5 : 3) * dt))
    camera.position.copy(camPos)
    camera.lookAt(me.x + fx * 4, chaseCam ? 1.2 : 0, me.z + fz * 4)

    // Keep the sun and its shadow frustum centred on the player.
    sun.position.set(me.x + 55, 80, me.z - 35)
    sun.target.position.set(me.x, 0, me.z)
  }

  frame()
}
