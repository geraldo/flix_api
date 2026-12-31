# flix_api

JSON REST API serving environmental data from PostgreSQL using FastAPI.

For now it does show all sensor points from layer `punto_investigacion` with the water level from table `muestra_agua`.

For the selected sensor point it dows list all measured parameters from table `tipo_analisis_agua` and then shows values from table `result_param_agua` in a Plotly diagram.

[[ER Diagram of the used tables]]((docs/flixapi.png))