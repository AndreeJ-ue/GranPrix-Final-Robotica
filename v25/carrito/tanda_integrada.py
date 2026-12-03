"""Reproduccion LOGICA de laboratorio de registros historicos.
No es una tanda ROS ni una carrera oficial. Sin motores ni autorizacion fisica.
"""
import argparse
import csv
import json
import math
import uuid
from pathlib import Path
from datetime import datetime
from time import monotonic
from carrito.comunicacion_mqtt import ClienteLocal, solicitud, PoseDock
from integracion.contrato_virtual import convertir
from integracion.registro_mqtt_virtual import RegistroMQTTVirtual
from integracion.v25.servicio_mqtt_aislado import EstacionProceso

def escribir_csv(ruta, campos, filas):
    with ruta.open("w", newline="", encoding="utf-8") as f:
        w=csv.DictWriter(f, fieldnames=campos)
        w.writeheader()
        w.writerows(filas)

def ejecutar(origen, salida, mqtt=False):
    origen, salida = Path(origen), Path(salida)
    with (origen/"pits_vision.csv").open() as f:
        datos=list(csv.DictReader(f))
    filas=[r for r in datos if r["operacion"]=="intercambio"]
    esperados=[(v,n) for v in range(1,5) for n in range(1,5)]
    if [(int(r["vuelta"]),int(r["dock"])) for r in filas]!=esperados:
        raise ValueError("Secuencia historica incorrecta")
    if any(r["ok"]!="True" for r in filas):
        raise ValueError("Registro historico contiene fallos")
    if not datos or datos[-1]["operacion"]!="retorno" or datos[-1]["ok"]!="True":
        raise ValueError("Falta retorno historico final")
    salida.mkdir(parents=True,exist_ok=False)
    registro=RegistroMQTTVirtual(salida/"mensajes.csv")
    raiz="laboratorio/v25/"+uuid.uuid4().hex
    servicios={}
    cliente=None
    pieza=None
    pits=[]
    vueltas=[]
    comienzo=monotonic()
    error=None
    try:
        for n in range(1,5):
            servicios[n]=EstacionProceso(n,raiz,mqtt)
        if mqtt:
            cliente=ClienteLocal("v25-car-"+raiz.split("/")[-1],
                                 [raiz+"/+/+/resultado"])
        for i,r in enumerate(filas,1):
            n,v=int(r["dock"]),int(r["vuelta"])
            # Magnitudes historicas, no reconstruccion de pose con signo.
            dx=float(r["despues_cm"])/100
            a=float(r["despues_deg"])
            if not (math.isfinite(dx) and math.isfinite(a) and 0<=dx<=.04 and 0<=a<=6):
                raise ValueError("Magnitudes historicas fuera de criterio")
            req=solicitud(1,n,PoseDock(dx,0,a),pieza)
            top= f"{raiz}/e{n}/{i}"
            t0=monotonic()
            registro.registrar("TX",top+"/solicitud",req)
            if cliente:
                cliente.enviar(top+"/solicitud",req)
                res=cliente.recibir(top+"/resultado")
            else:
                res=servicios[n].consultar("solicitud",req,"resultado")
            registro.registrar("RX",top+"/resultado",res)
            if type(res.get("ts")) not in (int,float) or not math.isfinite(res["ts"]) or res["ts"]<req["ts"]:
                raise ValueError("Respuesta anterior a solicitud")
            resultado=convertir(n,res)
            pits.append(dict(vuelta=v,dock=n,pieza_entrada=pieza,
                             pieza_salida=resultado.pieza_dejo,
                             latencia_ms=(monotonic()-t0)*1000,
                             t_cambio_modelo_s=resultado.t_cambio,
                             error_historico_cm=dx*100,angulo_historico_deg=a))
            pieza=resultado.pieza_dejo
            if n==4:
                if pieza is not None:
                    raise ValueError("Pieza final inesperada")
                vueltas.append(dict(ciclo_logico=v,intercambios=4,
                                    aceptacion_juez="NO_EVALUADA"))
            print(f"Ciclo logico {v} E{n}: OK",flush=True)
    except Exception as exc:
        error=repr(exc)
        raise
    finally:
        if cliente:
            cliente.cerrar()
        for s in servicios.values():
            s.cerrar()
        escribir_csv(salida/"pits.csv", ["vuelta","dock","pieza_entrada","pieza_salida",
                     "latencia_ms","t_cambio_modelo_s","error_historico_cm","angulo_historico_deg"],pits)
        escribir_csv(salida/"vueltas.csv",["ciclo_logico","intercambios","aceptacion_juez"],vueltas)
        escribir_csv(salida/"intervenciones.csv",["evento","motivo"],
                     [{"evento":"fallo_logico","motivo":error}] if error else [])
        resumen=dict(modo="reproduccion_logica",transporte="MQTT local 18883" if mqtt else "IPC",
                     origen=str(origen),estado="FIN_LOGICO" if len(pits)==16 and not error else "FALLA",
                     intercambios=len(pits),ciclos_logicos=len(vueltas),
                     duracion_proceso_s=monotonic()-comienzo,
                     vueltas_aceptadas_juez=None,integracion_ros=False,
                     validacion_fisica=False,error=error,
                     sensores="No generados; origen historico separado")
        (salida/"resumen.json").write_text(json.dumps(resumen,indent=2),encoding="utf-8")
    print(json.dumps(resumen,indent=2))
    return resumen

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--origen",type=Path,default=Path("evidencias/tanda_v25_20261201_173621"))
    p.add_argument("--salida",type=Path,default=None)
    p.add_argument("--mqtt-laboratorio",action="store_true",help="Solo broker local 18883 y namespace laboratorio/v25")
    a=p.parse_args()
    ejecutar(a.origen,a.salida or Path("evidencias")/("reproduccion_"+datetime.now().strftime("%Y%m%d_%H%M%S_%f")),a.mqtt_laboratorio)
if __name__=="__main__":
    main()
