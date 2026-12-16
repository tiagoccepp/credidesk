"""Canonical synthetic consumer-credit knowledge base (single source of truth)."""

from __future__ import annotations

KNOWLEDGE_BASE_DOCS: list[dict[str, str]] = [{'doc_id': 'DOC-PAY-01',
  'title': 'Medios y canales habilitados para pago de resumen',
  'category': 'payment_methods',
  'tags': 'pago pagar resumen redpagos abitab portal web debito automatico farmashop paganza '
          'mi dinero',
  'content': 'El resumen mensual de la tarjeta CrediDesk puede abonarse en pesos uruguayos '
             '($U) a través de: (1) Portal web oficial pagos.credidesk.uy con débito bancario '
             'sin costo adicional; (2) Redes de cobranza RedPagos y Abitab presentando número '
             'de cédula de identidad o código de barras del estado de cuenta; (3) Billeteras '
             'digitales habilitadas (Mi Dinero y Paganza); y (4) Adhesión a débito automático '
             'desde cuenta bancaria. Los pagos realizados antes de las 17:00 hs se acreditan '
             'en hasta 24 horas hábiles; los pagos en fin de semana o feriados impactan el '
             'siguiente día hábil.'},
 {'doc_id': 'DOC-PAY-02',
  'title': 'Pago mínimo, pago total e intereses por financiación',
  'category': 'payment_methods',
  'tags': 'pago minimo pago total vencimiento intereses mora saldo financiado',
  'content': 'Abonar el pago total antes de la fecha de vencimiento evita intereses de '
             'financiación sobre compras en un pago o cuotas sin recargo. Si se abona '
             'únicamente el pago mínimo o un monto parcial entre el mínimo y el total, el '
             'saldo impago restante genera intereses compensatorios según la tasa efectiva '
             'anual (TEA) vigente publicada en el estado de cuenta. Los pagos inferiores al '
             'mínimo generan mora a partir del día hábil posterior al vencimiento.'},
 {'doc_id': 'DOC-CARD-01',
  'title': 'Requisitos para solicitar tarjeta de crédito titular',
  'category': 'card_application_sales',
  'tags': 'solicitar tarjeta nueva requisitos edad ingresos antiguedad laboral clearing cedula '
          'recibo sueldo',
  'content': 'Para solicitar una tarjeta de crédito titular CrediDesk (Local o Internacional) '
             'se requiere: (1) Ser mayor de 18 años con Cédula de Identidad uruguaya vigente; '
             '(2) Ingreso líquido mínimo de $U 24.000 mensuales; (3) Antigüedad laboral mínima '
             'de 6 meses para empleados dependientes o 12 meses de actividad registrada para '
             'independientes; (4) Constancia de domicilio (factura de UTE, OSE o Antel) y '
             'último recibo de sueldo o certificado de ingresos; y (5) Evaluación crediticia '
             'favorable sin incumplimientos vigentes en Clearing de Informes.'},
 {'doc_id': 'DOC-CARD-02',
  'title': 'Tarjetas adicionales para familiares',
  'category': 'card_application_sales',
  'tags': 'tarjeta adicional adicionales hijos mayores 15 anos costo limite compartido',
  'content': 'Cada titular con cuenta al día puede solicitar hasta 4 tarjetas adicionales sin '
             'costo de emisión ni mantenimiento anual. Los adicionales deben ser mayores de 15 '
             'años y presentar Cédula de Identidad vigente. El límite de crédito es compartido '
             'con la tarjeta titular y el titular puede fijar topes mensuales individuales por '
             'adicional desde el portal de autogestión.'},
 {'doc_id': 'DOC-ADV-01',
  'title': 'Condiciones de adelanto de efectivo en cuotas',
  'category': 'cash_advance_sales',
  'tags': 'adelanto efectivo prestamo cuotas 6 9 12 redpagos retiro tasa tea condiciones',
  'content': 'Los titulares con cuenta al día y más de 3 meses de antigüedad pueden solicitar '
             'adelantos de efectivo desde $U 2.000 hasta su límite disponible de adelanto '
             '(tope estándar $U 120.000 según evaluación). Los plazos habilitados son 6, 9 o '
             '12 cuotas fijas mensuales en pesos uruguayos, con TEA de referencia del 58% '
             'anual más un cargo administrativo fijo del 2,5% sobre el capital solicitado '
             '(sujeto a aprobación crediticia). Una vez aprobado, el efectivo se retira en '
             'cualquier sucursal de RedPagos con Cédula de Identidad y tarjeta vigente, o por '
             'acreditación bancaria.'},
 {'doc_id': 'DOC-POL-01',
  'title': 'Política de devoluciones, anulación de compras y contracargos',
  'category': 'policy_and_terms_rag',
  'tags': 'devolucion devoluciones reintegro anulacion compra contracargo cobro duplicado '
          'desconocimiento plazo',
  'content': 'Cuando un comercio realiza una devolución o anulación de compra, el reintegro se '
             'refleja en el estado de cuenta en un plazo de 5 a 10 días hábiles desde la '
             'confirmación del comercio. En caso de cobro duplicado, monto incorrecto o '
             'consumo no reconocido, el titular dispone de hasta 60 días corridos desde el '
             'cierre del estado de cuenta para iniciar un reclamo formal (contracargo). '
             'Durante el análisis del área de Contracargos (SLA de respuesta inicial: 48 horas '
             'hábiles; resolución: hasta 15 días hábiles), el monto en disputa puede quedar en '
             'revisión preventiva según evidencia aportada.'},
 {'doc_id': 'DOC-POL-02',
  'title': 'Baja y cancelación definitiva de la tarjeta',
  'category': 'policy_and_terms_rag',
  'tags': 'baja cancelar cancelacion cerrar cuenta tarjeta saldo pendiente cuotas futuras',
  'content': 'El titular puede solicitar la baja definitiva de la tarjeta en cualquier momento '
             'sin penalidad por cancelación anticipada. La baja bloquea inmediatamente nuevos '
             'consumos, pero las cuotas pendientes ya pactadas y el saldo adeudado continúan '
             'venciendo conforme al calendario original hasta su cancelación total. Para '
             'confirmar la baja se requiere validación de identidad y emisión de número de '
             'gestión por escrito.'},
 {'doc_id': 'DOC-POL-03',
  'title': 'Términos de privacidad, datos personales y normativa BCU',
  'category': 'policy_and_terms_rag',
  'tags': 'privacidad datos personales bcu banco central transparencia contrato terminos '
          'condiciones reclamos',
  'content': 'CrediDesk opera bajo prácticas alineadas a la Ley 18.331 de Protección de Datos '
             'Personales y a la Recopilación de Normas de Regulación y Control del Sistema '
             'Financiero (RNRCSF) del Banco Central del Uruguay. El cliente tiene derecho a '
             'recibir copia íntegra de su contrato, detalle de TEA, costos totales y respuesta '
             'fundada por escrito ante cualquier reclamo formal en un plazo máximo de 15 días '
             'corridos.'},
 {'doc_id': 'DOC-FEE-01',
  'title': 'Comisiones, costo de renovación anual y emisión de plástico',
  'category': 'policy_and_terms_rag',
  'tags': 'comision comisiones costo anual renovacion mantenimiento reimpresion plastico envio '
          'resumen',
  'content': 'El costo de mantenimiento y renovación anual de la tarjeta Local es de $U 1.650 '
             '+ IVA (bonificado al 100% durante el primer año) y de la tarjeta Internacional '
             'es de $U 2.900 + IVA. El estado de cuenta digital enviado por correo electrónico '
             'o consultado en la app no tiene costo. La reimpresión de plástico por deterioro '
             'o extravío tiene un cargo de $U 350 + IVA; la reposición por robo con denuncia '
             'policial es sin costo.'},
 {'doc_id': 'DOC-FRAUD-01',
  'title': 'Protocolo de urgencia por robo, extravío o fraude',
  'category': 'card_loss_or_fraud_p1',
  'tags': 'robo extravio perdida fraude bloqueo tarjeta emergencia 24 horas denuncia',
  'content': 'Ante robo, hurto, extravío o sospecha de fraude, la tarjeta debe bloquearse '
             'preventivamente de forma inmediata. El bloqueo impide nuevas autorizaciones en '
             'comercios físicos y online, aunque mantiene activos los débitos automáticos '
             'preautorizados hasta que el cliente gestione el cambio con el comercio. La línea '
             'de emergencias de bloqueos funciona las 24 horas los 365 días en el 0800-8899 '
             '(interno 1). Una vez registrado el bloqueo, la emisión del nuevo plástico demora '
             'entre 3 y 5 días hábiles en Montevideo y hasta 7 días hábiles en el interior.'},
 {'doc_id': 'DOC-BEN-01',
  'title': 'Planes opcionales de asistencia y seguros',
  'category': 'policy_and_terms_rag',
  'tags': 'asistencia seguro hogar vial medica legal baja seguro opcional',
  'content': 'Los planes de asistencia opcionales (Hogar, Vial y Asistencia Médica Telefónica) '
             'son servicios complementarios voluntarios con débito mensual en el estado de '
             'cuenta. La adhesión requiere consentimiento expreso del titular y puede darse de '
             'baja en cualquier momento antes del cierre del ciclo para que no se facture en '
             'el período siguiente.'},
 {'doc_id': 'DOC-BCU-01',
  'title': 'Horario de atención humana y escalamiento a Nivel 2',
  'category': 'human_handoff',
  'tags': 'horario atencion humano operador telefono sucursal montevideo contacto',
  'content': 'La atención con operadores humanos para gestiones generales funciona de lunes a '
             'viernes de 10:00 a 17:00 hs por teléfono (2902-0000) o correo de soporte. El '
             'canal de bloqueos por robo o fraude atiende 24/7. Los casos complejos '
             '(contracargos P1, reestructuración de deuda o verificación documental) se '
             'derivan automáticamente a Nivel 2 con número de ticket y seguimiento por '
             'correo.'}]
