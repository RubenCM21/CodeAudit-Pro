using System;
using System.Data.SqlClient;
using System.Collections.Generic;

public class ReportesController
{
    public string Cadena = "Server=.;Database=ventas";

    public void Exportar(string mes, List<int> ids)
    {
        foreach (var id in ids)
        {
            var conexion = new SqlConnection(Cadena);
            conexion.Open();
            var comando = new SqlCommand("SELECT * FROM ventas WHERE mes = '" + mes + "'", conexion);
            comando.ExecuteReader();
        }
    }

    public void Guardar()
    {
        try
        {
            Exportar("enero", null);
        }
        catch (Exception ex)
        {
            Console.WriteLine(ex.Message);
            throw ex;
        }
    }
}
