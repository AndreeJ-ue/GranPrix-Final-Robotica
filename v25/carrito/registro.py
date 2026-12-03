"""Exportación de evidencia VIRTUAL de la demo. No registra sensores ni hardware."""
import argparse
import csv
import json
from pathlib import Path
from .maquina_estados import demo

# Cabeceras preliminares según sección 9 del enunciado; falta el validador oficial.
CAMPOS = {
    'sensores.csv': 't,x,y,theta,v,w,ax,ay,az,gx,gy,gz,bateria',
    'vueltas.csv': 'vuelta,inicio,fin,tiempo,s1,s2,s3,s4,intervenciones,valida',
    'pits.csv': 'vuelta,estacion,llegada,tiempo_pit,error_pos_antes,error_ang_antes,error_pos_despues,error_ang_despues,reintentos,cd,ca,pieza,estado',
    'intervenciones.csv': 'tiempo,tipo,origen,descripcion',
    'mensajes.csv': 'topico,hora,contenido',
    'estados_virtuales.csv': 't,estado,estacion,vueltas,pieza',
}

def _r(t):
    return round(t, 6)

def filas_historial(m, duracion):
    filas = {nombre: [] for nombre in CAMPOS}
    pit = None
    salida = None
    sectores = {}
    inicio_vuelta = 0.
    vuelta = 0
    for t, estado, dock, vueltas, pieza in m.historial:
        filas['estados_virtuales.csv'].append((_r(t),estado,dock,vueltas,pieza or 'vacío'))
        if estado == 'ACOPLANDO':
            if salida is not None:
                sectores[(dock-2)%4+1] = _r(t-salida)
                salida = None
            pit = (t,dock)
        if vueltas > vuelta:
            filas['vueltas.csv'].append((vueltas,_r(inicio_vuelta),_r(t),_r(t-inicio_vuelta),*(sectores.get(i,'') for i in range(1,5)),0,1))
            inicio_vuelta=t; vuelta=vueltas; sectores={}
        if estado == 'NAVEGANDO':
            salida=t
        if estado in ('SALIENDO','FALLA') and pit is not None:
            llegada, estacion=pit
            filas['pits.csv'].append((vuelta+1,estacion,_r(llegada),_r(t-llegada),'','','','','','','',pieza or 'vacío', 'intercambio_ok' if estado=='SALIENDO' else 'falla'))
            pit=None
        if estado == 'FIN' and pit is not None:
            # La verificación al retornar a E1 no es un intercambio adicional.
            pit=None
    if m.estado == 'FALLA' and vuelta < 4:
        filas['vueltas.csv'].append((vuelta+1,_r(inicio_vuelta),_r(duracion),_r(duracion-inicio_vuelta),*(sectores.get(i,'') for i in range(1,5)),0,0))
    return filas

def exportar(salida, estres=False):
    salida=Path(salida)
    m,t=demo(verbose=False,estres=estres)
    filas=filas_historial(m,t)
    # Nunca se pisa una tanda anterior ni se escribe en la raíz del proyecto.
    salida.mkdir(parents=True,exist_ok=False)
    for nombre, campos in CAMPOS.items():
        with (salida/nombre).open('x',encoding='utf-8',newline='') as f:
            w=csv.writer(f); w.writerow(campos.split(',')); w.writerows(filas[nombre])
    resumen={
        'origen':'demostración cinemática virtual, NO evidencia oficial',
        'escenario':'estres' if estres else 'nominal',
        'reloj':'segundos virtuales desde inicio; no NTP',
        'estado':m.estado,'motivo':m.motivo,'vueltas_validas_virtuales':m.vueltas,
        'intercambios_virtuales':m.paradas,'tiempo_virtual_s':_r(t),
        'cd_final':m.calibrador.cd,'ca_final':m.calibrador.ca,
        'filas':{k:len(v) for k,v in filas.items()},
        'limitaciones':[
            'sensores.csv y mensajes.csv: solo cabeceras; no hay capturas ROS/MQTT en esta demo.',
            'intervenciones.csv vacío: no hay acciones humanas en esta corrida autónoma virtual; no registra clics del dashboard.',
            'pits.csv: tiempos hasta resultado/falla; errores, reintentos y escalas por parada no se conservaron y quedan vacíos.',
            'vueltas.csv: sectores de navegación sin pits; total incluye pits y verificación final al retornar a E1.',
            'La última verificación de E1 figura en estados_virtuales.csv, sin intercambio adicional.',
            'Sin videos ni rosbag. Cabeceras provisionales; validador oficial no disponible en el ZIP revisado.'
        ]}
    (salida/'resumen.json').write_text(json.dumps(resumen,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return resumen

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--demo',action='store_true',required=True)
    p.add_argument('--estres',action='store_true')
    p.add_argument('--salida',required=True)
    a=p.parse_args()
    try: r=exportar(a.salida,a.estres)
    except FileExistsError: p.error('La carpeta ya existe; elija una nueva para no sobrescribir evidencias.')
    print(f"{r['estado']}: {r['vueltas_validas_virtuales']}/4 vueltas; {r['intercambios_virtuales']}/16 intercambios; {r['tiempo_virtual_s']:.2f} s virtuales")
    for k,v in r['filas'].items(): print(f'{k}: {v} filas')
    print('Archivos en:',a.salida)
    print('EVIDENCIA VIRTUAL PARCIAL. Consulte resumen.json.')

if __name__=='__main__': main()
