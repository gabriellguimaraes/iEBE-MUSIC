#!/usr/bin/env bash

run=${1%/}

runfoldername=`echo $run | rev | cut -d "/" -f 1 | rev`

mkdir -p $runfoldername
(
    cd $runfoldername
    cp $run/*.py ./ 2>/dev/null
    cp $run/*.sh ./ 2>/dev/null
    cp $run/*.submit ./ 2>/dev/null

    branches="no_afterburner iss_decays urqmd_full urqmd_decays"
    found_multi=false
    for branch in $branches
    do
        branch_folder="SPVN_RESULTS_${branch}"
        mkdir -p $branch_folder
        find $run -type f -name "spvn_results_*_${branch}.h5" -exec cp {} $branch_folder/ \;
        if ls $branch_folder/*.h5 >/dev/null 2>&1; then
            found_multi=true
            ../combine_multiple_hdf5.py $branch_folder
            mv ${branch_folder}.h5 ${runfoldername}_${branch}.h5
        fi
        rm -fr $branch_folder
    done

    if [ "$found_multi" = false ]; then
        spvn_folder="SPVN_RESULTS"
        mkdir -p $spvn_folder
        find $run -type f -name "spvn_results_*.h5" -exec cp {} $spvn_folder/ \;
        ../combine_multiple_hdf5.py $spvn_folder
        mv ${spvn_folder}.h5 ${runfoldername}.h5
        rm -fr $spvn_folder
    fi
)
