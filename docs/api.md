# HTTP API RoboWeb v1

Описание HTTP API приложения RoboWeb. Все пути от корня одного origin. Время UTC ISO 8601. JSON UTF-8. ID — положительные целые. Коллекции — массивы без обёртки. У каждого объекта БД есть id.

## HTTP-сервер

Из examples/robot_cell/static раздавать GET / (index.html), /style.css, /app.js с подходящими MIME. Разделять путь и query. App.get/post/delete(pattern) декорируют handler(request, **params). Для {id:int} передать int. Синхронный handler запускать в executor. Request.json — декодированный объект. JSONResponse(data, status=200). StreamingResponse(chunks, content_type) получает асинхронный итератор bytes. Обычный ответ имеет Content-Length в байтах. Для потоков конец по закрытию соединения. Ограничить размеры и ожидание запроса, отклонять Transfer-Encoding и повторный Content-Length. Для SSE и MJPEG отдельные сроки ожидания записи.

Только локальный режим 127.0.0.1:8080. Проверять Host. Для POST и DELETE проверять Origin на точное совпадение с адресом приложения и X-RoboWeb: 1. Не включать CORS. Не публиковать управление в сеть. POST имеет Content-Type application/json. DELETE без тела. Ошибки 400, 403, 404, 405, 409, 422, 503 с {"error":"текст"}. При тайм-ауте не повторять команды автоматически.

## Состояние и управление

GET /api/state и каждое событие GET /api/telemetry возвращают снимок такого вида (числа условны)

    {"fsm":"IDLE","safety":"OK","hz":30,"joints":[{"deg":1,"ma":100,"c":33},{"deg":2,"ma":null,"c":null},{"deg":3,"ma":null,"c":null},{"deg":4,"ma":null,"c":null},{"deg":5,"ma":null,"c":null},{"deg":6,"ma":null,"c":null}]}

Порядок shoulder_pan, shoulder_lift, elbow_flex, wrist_flex, wrist_roll, gripper. Проверить реальные единицы в адаптере, особенно для захвата. Проценты не выдавать за градусы. Ток в мА, температура °C. При отсутствии этих каналов передавать null. Состояния UI IDLE, RUNNING, PAUSED, FAULT. Подробный этап FSM можно передать в phase. safety OK или BLOCKED. Прекратить выдавать устаревшие снимки при потере связи. Пульт блокирует запуск через 2 секунды тишины.

- GET /api/joints — массив joints. GET /api/joints/{id:int} — элемент с номером 1…6.
- GET /api/telemetry — text/event-stream, запись data: <однострочный JSON> и два LF. Без именованного event. Около 10 Гц.
- GET /api/cameras/overhead и /api/cameras/wrist — multipart/x-mixed-replace; boundary=frame. Части --frame, Content-Type: image/jpeg, Content-Length, пустая строка, JPEG, CRLF. Разделители строк CRLF.
- POST /api/control/start, /api/control/pause, /api/control/stop и /api/scenarios/{id:int}/run принимают {}. Успех 202 {"accepted":true} означает принятие в очередь. Фактический результат через SSE. start из PAUSED продолжает цикл. run только из IDLE.
- Проверять разрешение движения и допустимость поз в контроллере при исполнении. Stop обрабатывать приоритетно с отменой ожидающих запусков. При потере связи следовать политике watchdog стенда. Не полагаться на состояние кнопок. Не подключать второй процесс к уже открытым камерам или serial.

## Хранилище

- GET /api/poses → [{"id":1,"name":"Home","joints":[0,1,2,3,4,5]}].
- POST /api/poses принимает {"name":"Home"}. Брать актуальную позу у robot.snapshot() только в IDLE. Возвращать созданную запись и 201.
- DELETE /api/poses/{id:int} → 204 без тела. Для используемой позы 409.
- GET /api/scenarios → [{"id":2,"name":"Cycle","pose_ids":[1,1]}].
- POST /api/scenarios принимает {"name":"Cycle","pose_ids":[1,1]}. Проверять существование всех поз, сохранить порядок и повторы, вернуть 201 и объект. Имя 1–60 символов после trim.
- GET /api/episodes → [{"id":3,"at":"2026-12-19T10:00:00Z","success":true,"duration":2.4,"safety_events":0}]. Сначала новые, duration в секундах. Результаты выполнения записываются через Store.record.

## Чек-лист интеграционных испытаний

Открыть / без ?demo, проверить SSE и оба изображения. Сохранить две позы, повторить первую в конце сценария. Проверить 409 при удалении занятой позы. Запустить, приостановить, продолжить, проверить журнал. Отключить SSE и убедиться, что запуск заблокирован. Отдельно проверить stop при заполненной очереди. Сопоставить частоту и максимальную задержку цикла до и после подключения клиентов.
