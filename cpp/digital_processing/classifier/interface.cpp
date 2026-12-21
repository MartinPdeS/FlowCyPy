#include <pybind11/numpy.h>
#include <pybind11/pybind11.h>

#include <string>
#include <vector>

#include "classifier.h"

namespace py = pybind11;

namespace {
std::vector<std::vector<double>> feature_matrix(py::array_t<double, py::array::c_style | py::array::forcecast> values) {
    py::buffer_info buffer = values.request();

    if (buffer.ndim != 2)
        throw py::value_error("Expected a two-dimensional feature matrix.");

    const std::size_t number_of_samples = static_cast<std::size_t>(buffer.shape[0]);
    const std::size_t number_of_features = static_cast<std::size_t>(buffer.shape[1]);

    const double *data_pointer = static_cast<double *>(buffer.ptr);

    std::vector<std::vector<double>> data_matrix(number_of_samples, std::vector<double>(number_of_features));

    for (std::size_t sample_index = 0; sample_index < number_of_samples; ++sample_index)
        for (std::size_t feature_index = 0; feature_index < number_of_features; ++feature_index)
            data_matrix[sample_index][feature_index] = data_pointer[sample_index * number_of_features + feature_index];

    if (data_matrix.empty() || data_matrix.front().empty())
        throw py::value_error("Expected a nonempty feature matrix.");

    for (const auto &row : data_matrix)
        for (double value : row)
            if (!std::isfinite(value))
                throw py::value_error("Features must be finite.");
    return data_matrix;
}

py::array_t<int> vector_to_numpy_array(const std::vector<int> &labels) {
    py::array_t<int> label_array(labels.size());

    py::buffer_info buffer = label_array.request();
    int *output_pointer = static_cast<int *>(buffer.ptr);

    for (std::size_t label_index = 0; label_index < labels.size(); ++label_index)
        output_pointer[label_index] = labels[label_index];

    return label_array;
}

} // namespace

PYBIND11_MODULE(classifier, module) {
    py::class_<KmeansClassifier>(module, "KmeansClassifier", R"doc(
        Cluster rows of a numeric feature matrix using seeded K-means.
    )doc")
        .def(py::init<std::size_t>(), py::arg("number_of_clusters"))
        .def_readonly("number_of_clusters", &KmeansClassifier::number_of_cluster)
        .def("__repr__", [](const KmeansClassifier &self) { return "KmeansClassifier(number_of_clusters=" + std::to_string(self.number_of_cluster) + ")"; })
        .def(
            "fit_predict",
            [](const KmeansClassifier &classifier, py::array_t<double, py::array::c_style | py::array::forcecast> features, unsigned int seed) {
                auto matrix = feature_matrix(features);

                if (classifier.number_of_cluster == 0 || classifier.number_of_cluster > matrix.size())
                    throw py::value_error("Cluster count must be between one and the number of observations.");

                std::vector<int> labels;
                {
                    py::gil_scoped_release release;
                    labels = classifier.run(matrix, seed);
                }
                return vector_to_numpy_array(labels);
            },
            py::kw_only(),
            py::arg("features"),
            py::arg("seed") = 42,
            "Cluster a numeric (observations, features) matrix and return one integer label per row."
        );

    py::class_<DbscanClassifier>(module, "DBScanClassifier", R"doc(
        Group events by density in detector-feature space. epsilon sets the neighborhood
        radius and minimum_samples the minimum neighborhood count. Noise points receive
        label -1.
    )doc")
        .def(py::init<double, std::size_t>(), py::arg("epsilon"), py::arg("minimum_samples"))
        .def_readonly("epsilon", &DbscanClassifier::epsilon)
        .def_readonly("minimum_samples", &DbscanClassifier::minimum_samples)
        .def("__repr__", [](const DbscanClassifier &self) { return "DBScanClassifier(epsilon=" + std::to_string(self.epsilon) + ", minimum_samples=" + std::to_string(self.minimum_samples) + ")"; })
        .def(
            "fit_predict",
            [](const DbscanClassifier &classifier, py::array_t<double, py::array::c_style | py::array::forcecast> features) {
                auto matrix = feature_matrix(features);

                std::vector<int> labels;
                {
                    py::gil_scoped_release release;
                    labels = classifier.run(matrix);
                }
                return vector_to_numpy_array(labels);
            },
            py::kw_only(),
            py::arg("features"),
            "Cluster a numeric (observations, features) matrix and return one integer label per row."
        );
}
