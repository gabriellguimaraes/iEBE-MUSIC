#!/usr/bin/env python3
"""This script generates the job submission script on OSG"""


import sys
from os import path, makedirs
import importlib.util
import random

FILENAME = "singularity.submit"
MULTI_AFTERBURNER_CHOICES = [
    "no_afterburner",
    "iss_decays",
    "urqmd_full",
    "urqmd_decays",
]


def normalize_multi_afterburner_choices(control_dict):
    choices = control_dict.get("afterburner_choices",
                               MULTI_AFTERBURNER_CHOICES)
    if isinstance(choices, str):
        choices = [item.strip() for item in choices.split(",")]
    choices = [str(choice).lower() for choice in choices if str(choice)]
    unknown_choices = [
        choice for choice in choices if choice not in MULTI_AFTERBURNER_CHOICES
    ]
    if len(choices) != len(set(choices)):
        raise ValueError("afterburner_choices contains duplicate entries")
    if len(choices) < 2 or len(choices) > 4:
        raise ValueError("afterburner_choices must contain 2 to 4 branches")
    if unknown_choices:
        raise ValueError("Unknown afterburner choices: {}".format(
            ", ".join(unknown_choices)))
    return choices


def load_parameter_module(param_file):
    spec = importlib.util.spec_from_file_location("iebe_osg_parameters",
                                                  path.abspath(param_file))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def infer_afterburner_outputs(param_file):
    if not path.exists(param_file):
        return ("urqmd", [])
    module = load_parameter_module(param_file)
    afterburner_type = module.control_dict.get("afterburner_type",
                                               "UrQMD").lower()
    if afterburner_type == "multi":
        return (afterburner_type,
                normalize_multi_afterburner_choices(module.control_dict))
    return (afterburner_type, [])


def transfer_output_files_line(para_dict_):
    event_folder = "playground/event_0/EVENT_RESULTS_$(Process)"
    if para_dict_["transfer_output_mode"] == "event_folder":
        return event_folder
    afterburner_type, choices = infer_afterburner_outputs(
        para_dict_["paraFile"])
    if afterburner_type == "multi":
        return ", ".join([
            "{0}/spvn_results_$(Process)_{1}.h5".format(event_folder, choice)
            for choice in choices
        ])
    return "{}/spvn_results_$(Process).h5".format(event_folder)


def extract_transfer_output_mode(argv):
    transfer_output_mode = "h5"
    cleaned_argv = [argv[0]]
    iarg = 1
    while iarg < len(argv):
        if argv[iarg] == "--transfer_output_mode":
            try:
                transfer_output_mode = argv[iarg + 1]
            except IndexError:
                raise ValueError("--transfer_output_mode requires a value")
            iarg += 2
        else:
            cleaned_argv.append(argv[iarg])
            iarg += 1
    if transfer_output_mode not in ("h5", "event_folder"):
        raise ValueError("--transfer_output_mode must be h5 or event_folder")
    return transfer_output_mode, cleaned_argv


def print_usage():
    """This function prints out help messages"""
    print("Usage: {} ".format(sys.argv[0].split("/")[-1])
      + "Njobs Nevents_per_job N_threads SingularityImage ParameterFile "
      + "jobId [bayesFile] [seed_base] [--transfer_output_mode h5|event_folder]")


def write_submission_script(para_dict_):
    jobName = "iEBEMUSIC_{}".format(para_dict_["job_id"])
    if para_dict_.get("seed_base", -1) >= 0:
        random_seed = para_dict_["seed_base"]
    else:
        random_seed = random.SystemRandom().randint(0, 10000000)
    imagePathHeader = "osdf://"
    script = open(FILENAME, "w")
    if para_dict_["bayesFlag"]:
        script.write("""universe = vanilla
executable = run_singularity.sh
arguments = {0} $(Process) {1} {2} {3} {4}
""".format(para_dict_["paraFile"], para_dict_["n_events_per_job"],
           para_dict_["n_threads"], random_seed, para_dict_["bayesFile"]))
    else:
        script.write("""universe = vanilla
executable = run_singularity.sh
arguments = {0} $(Process) {1} {2} {3}
""".format(para_dict_["paraFile"], para_dict_["n_events_per_job"],
           para_dict_["n_threads"], random_seed))
    script.write("""
JobBatchName = {0}

should_transfer_files = YES
WhenToTransferOutput = ON_EXIT

+SingularityImage = "{1}"
Requirements = SINGULARITY_CAN_USE_SIF && StringListIMember("stash", HasFileTransferPluginMethods)
""".format(jobName, imagePathHeader + para_dict_["image_with_path"]))

    if para_dict_['bayesFlag']:
        script.write("""
transfer_input_files = {0}, {1}
""".format(para_dict_['paraFile'], para_dict_['bayesFile']))
    else:
        script.write("""
transfer_input_files = {0}
""".format(para_dict_['paraFile']))

    script.write(
            "transfer_checkpoint_files = playground/event_0/EVENT_RESULTS_$(Process).tar.gz\n")

    script.write("""
transfer_output_files = {0}

error = log/job.$(Cluster).$(Process).error
output = log/job.$(Cluster).$(Process).output
log = log/job.$(Cluster).$(Process).log

#+JobDurationCategory = "Long"
max_idle = 1000

# remove the failed jobs
periodic_remove = (ExitCode == 73)

# auto release hold jobs if they are caused by data transfer issues on OSG
periodic_release = ((HoldReasonCode == 13 || HoldReasonCode == 26) && (time() - EnteredCurrentStatus) > 1200 )

checkpoint_exit_code = 85

# Send the job to Held state on failure.
on_exit_hold = (ExitBySignal == True) || (ExitCode != 0 && ExitCode != 73)

# The below are good base requirements for first testing jobs on OSG,
# if you don't have a good idea of memory and disk usage.
request_cpus = {1:d}
request_memory = 2 GB
request_disk = 2 GB

# Queue one job with the above specifications.
queue {2:d}""".format(transfer_output_files_line(para_dict_),
                      para_dict_["n_threads"], para_dict_["n_jobs"]))
    script.close()


def write_job_running_script(para_dict_):
    script = open("run_singularity.sh", "w")
    script.write("""#!/usr/bin/env bash

parafile=$1
processId=$2
nHydroEvents=$3
nthreads=$4
seed=$5

# Run the singularity container
export PYTHONIOENCODING=utf-8
export PATH="${PATH}:/usr/lib64/openmpi/bin:/usr/local/gsl/2.5/x86_64/bin"
export LD_LIBRARY_PATH="${LD_LIBRARY_PATH}:/usr/local/lib:/usr/local/gsl/2.5/x86_64/lib64"

printf "Start time: `/bin/date`\\n"
printf "Job is running on node: `/bin/hostname`\\n"
printf "system kernel: `uname -r`\\n"
printf "Job running as user: `/usr/bin/id`\\n"

""")
    if para_dict_["bayesFlag"]:
        script.write("""bayesFile=$6

/opt/iEBE-MUSIC/generate_jobs.py -w playground -c OSG -par ${parafile} -id ${processId} -n_th ${nthreads} -n_urqmd ${nthreads} -n_hydro ${nHydroEvents} -seed ${seed} -b ${bayesFile} --nocopy --continueFlag
""")
    else:
        script.write("""
/opt/iEBE-MUSIC/generate_jobs.py -w playground -c OSG -par ${parafile} -id ${processId} -n_th ${nthreads} -n_urqmd ${nthreads} -n_hydro ${nHydroEvents} -seed ${seed} --nocopy --continueFlag
""")

    script.write("""
cd playground/event_0
mv EVENT_RESULTS_${processId}.tar.gz playground/event_0
bash submit_job.script
status=$?
if [ $status -ne 0 ]; then
    exit $status
fi
""")
    script.close()


def main(para_dict_):
    write_submission_script(para_dict_)
    write_job_running_script(para_dict_)
    logFolderName = "log"
    if not path.exists(logFolderName):
        makedirs(logFolderName)


if __name__ == "__main__":
    bayesFlag = False
    bayesFile = ""
    try:
        transferOutputMode, argv = extract_transfer_output_mode(sys.argv)
        N_JOBS = int(argv[1])
        N_EVENTS_PER_JOBS = int(argv[2])
        N_THREADS = int(argv[3])
        SINGULARITY_IMAGE_PATH = argv[4]
        SINGULARITY_IMAGE = SINGULARITY_IMAGE_PATH.split("/")[-1]
        PARAMFILE = argv[5]
        JOBID = argv[6]
        seedBase = -1

        if len(argv) >= 8:
            bayesFile = argv[7]
            bayesFlag = True

        if len(argv) >= 9:
            seedBase = int(argv[8])
    except (IndexError, ValueError) as e:
        print_usage()
        exit(0)

    para_dict = {
        'n_jobs': N_JOBS,
        'n_events_per_job': N_EVENTS_PER_JOBS,
        'n_threads': N_THREADS,
        'image_name': SINGULARITY_IMAGE,
        'image_with_path': SINGULARITY_IMAGE_PATH,
        'paraFile': PARAMFILE,
        'job_id': JOBID,
        'bayesFlag': bayesFlag,
        'bayesFile': bayesFile,
        'seed_base': seedBase,
        'transfer_output_mode': transferOutputMode,
    }

    main(para_dict)
